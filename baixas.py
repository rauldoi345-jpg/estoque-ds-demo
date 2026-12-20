# -*- coding: utf-8 -*-
"""
Baixa de estoque com valor -- e a separacao entre VENDER e CORRIGIR.

POR QUE EXISTE
  Ate aqui todo movimento negativo era a mesma coisa para o banco: um delta
  com um texto livre no motivo. "venda no balcao", "ajuste", "edicao manual".
  Isso responde QUANTO saiu, mas nao responde as duas perguntas que importam
  para o dono da loja:

    1. Quanto entrou de dinheiro?  -- o app guardava estoque, nunca valor.
    2. Isso foi venda ou foi conserto de contagem?  -- perder 3 pecas na
       prateleira e vender 3 pecas mexem no estoque igual e no caixa nao.

  Misturar as duas coisas envenena qualquer numero: quem soma toda saida como
  venda "fatura" cada peca quebrada, e quem nao soma nada fica sem faturamento.

O MODELO
  movimentos.tipo   -- classificacao de dinheiro, nao de estoque:
                       'venda'   saiu vendido (vale dinheiro)
                       'ajuste'  a contagem estava errada, ou a peca sumiu,
                                 quebrou, virou garantia, foi uso interno
                       'entrada' entrou peca (cadastro, compra, recontagem +)
  baixas            -- o cabecalho de uma baixa inteira: tipo, motivo,
                       subtotal, desconto, total. Uma linha por operacao,
                       nao por peca.
  movimentos.baixa_id -- amarra cada peca ao cabecalho.

  O valor mora no cabecalho porque desconto e da venda, nao da peca. Somar
  o bruto das linhas da o subtotal; o faturamento e sempre baixas.total.

  movimentos.custo_unitario -- o que a peca custava quando saiu. O lucro bruto
                       e faturamento menos a soma disso. Congelado na hora da
                       venda de proposito: lucro calculado com o custo de hoje
                       mudaria todo mes que a peca fosse recomprada mais caro.

O QUE O APP SABE E O QUE ELE NAO SABE
  Venda que veio do SITE chega pela sincronizacao como delta puro -- o preco
  praticado la nao viaja junto. Essas entram como tipo='venda' com valor NULL,
  e o resumo mostra quantas unidades ficaram sem valor em vez de inventar um
  preco. Numero estimado escondido no meio do faturamento e pior do que numero
  faltando com aviso.

A BAIXA INTEIRA VIAJA ENTRE AS MAQUINAS
  Venda feita no notebook tem que aparecer no PC do escritorio, senao existem
  tres caixas diferentes e nenhum deles e o caixa da loja. Entao a baixa sobe
  com cabecalho e itens, e a identidade dela e (dispositivo, remota_id): o id
  do SQLite so e unico dentro de cada instalacao.

  Por isso os numeros desta tela saem do CABECALHO, nao dos movimentos. O
  movimento de uma venda feita noutra maquina chega aqui como mexida de
  estoque -- ele nao sabe que foi venda, nem por quanto. Somar movimento e
  cabecalho contaria a mesma venda duas vezes; o cabecalho sozinho conta uma
  vez, venha de onde vier.

  Movimento que veio de outro computador entra com tipo='remoto' justamente
  para ficar de fora das duas contas. Antes entrava como 'ajuste', e as vendas
  do notebook apareciam no escritorio como "20 pecas em ajuste" -- numero que
  nao queria dizer nada.

  Estorno viaja como o resto: a baixa fica cancelada em todas. Mas estornar
  so se faz na maquina que vendeu, porque e la que estao os movimentos que
  devolvem as pecas ao estoque.
"""


# Motivos oferecidos na tela. A chave vai para o banco, o texto para a tela.
# Sao poucos de proposito: lista grande vira "outros" em 100% dos casos.
MOTIVOS_VENDA = [
    ('balcao',    'Venda no balcao'),
    ('whatsapp',  'Venda por WhatsApp / telefone'),
    ('entrega',   'Venda com entrega'),
    ('outra',     'Outra venda'),
]

MOTIVOS_AJUSTE = [
    ('contagem',  'Correcao de contagem (a prateleira tinha menos)'),
    ('perda',     'Perda, quebra ou extravio'),
    ('devolucao', 'Devolvida ao fornecedor'),
    ('garantia',  'Trocada em garantia'),
    ('interno',   'Uso interno da oficina'),
    ('outro',     'Outro motivo'),
]

_ROTULOS = dict(MOTIVOS_VENDA + MOTIVOS_AJUSTE)


def rotulo_motivo(chave):
    return _ROTULOS.get((chave or '').strip(), (chave or '').strip() or 'sem motivo')


def init_baixas(con):
    """Cria a tabela de baixas e as colunas de valor. Idempotente."""
    con.executescript("""
        CREATE TABLE IF NOT EXISTS baixas (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo         TEXT NOT NULL,           -- 'venda' | 'ajuste'
            motivo       TEXT,                    -- chave de MOTIVOS_*
            observacao   TEXT,
            origem       TEXT,                    -- 'aba' | 'balcao'
            pecas        INTEGER DEFAULT 0,
            subtotal     REAL DEFAULT 0,
            desconto     REAL DEFAULT 0,
            total        REAL DEFAULT 0,
            cancelada    INTEGER DEFAULT 0,
            cancelada_em TEXT,
            criado_em    TEXT
        );

        CREATE INDEX IF NOT EXISTS ix_baixas_data ON baixas (criado_em DESC);
    """)

    colunas_b = {r[1] for r in con.execute('PRAGMA table_info(baixas)')}
    if 'custo' not in colunas_b:
        # O custo das pecas da baixa, somado. Mora no cabecalho porque e dele
        # que sai o lucro agora -- inclusive o das baixas que vieram de outra
        # maquina, cujos movimentos nao existem aqui.
        con.execute('ALTER TABLE baixas ADD COLUMN custo REAL DEFAULT 0')
    if 'dispositivo' not in colunas_b:
        # NULL = feita nesta maquina. Preenchido = veio de outro computador.
        con.execute('ALTER TABLE baixas ADD COLUMN dispositivo TEXT')
    if 'remota_id' not in colunas_b:
        # O id que a baixa tem na maquina onde foi feita.
        con.execute('ALTER TABLE baixas ADD COLUMN remota_id INTEGER')

    con.executescript("""
        /* As pecas de cada baixa, uma linha por peca.
           Existem separadas dos movimentos porque baixa de outra maquina nao
           tem movimento aqui -- o estoque dela mexeu la. E porque movimento e
           historia de ESTOQUE, enquanto isto e historia de VENDA: as duas se
           pareciam so enquanto havia um computador so. */
        CREATE TABLE IF NOT EXISTS baixas_itens (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            baixa_id       INTEGER NOT NULL,
            codigo         TEXT,
            nome           TEXT,
            quantidade     INTEGER NOT NULL DEFAULT 0,
            preco          REAL,
            valor          REAL,
            custo_unitario REAL
        );
        CREATE INDEX IF NOT EXISTS ix_baixas_itens ON baixas_itens (baixa_id);
        CREATE UNIQUE INDEX IF NOT EXISTS ix_baixas_remota
            ON baixas (dispositivo, remota_id) WHERE dispositivo IS NOT NULL;
    """)

    colunas = {r[1] for r in con.execute('PRAGMA table_info(movimentos)')}
    if 'tipo' not in colunas:
        con.execute('ALTER TABLE movimentos ADD COLUMN tipo TEXT')
    if 'valor_unitario' not in colunas:
        con.execute('ALTER TABLE movimentos ADD COLUMN valor_unitario REAL')
    if 'valor_total' not in colunas:
        con.execute('ALTER TABLE movimentos ADD COLUMN valor_total REAL')
    if 'baixa_id' not in colunas:
        con.execute('ALTER TABLE movimentos ADD COLUMN baixa_id INTEGER')
    if 'custo_unitario' not in colunas:
        # O que a peca tinha custado, congelado na hora da venda. Sem isto o
        # lucro de marco seria calculado com o custo de hoje, e toda recompra
        # mais cara reescreveria o passado.
        con.execute('ALTER TABLE movimentos ADD COLUMN custo_unitario REAL')

    # Historico antigo: classifica pelo unico sinal que existia, o texto do
    # motivo. Valor fica NULL -- nao da para saber por quanto foi vendido em
    # agosto, e chutar o preco de hoje seria fabricar faturamento.
    con.execute("""
        UPDATE movimentos SET tipo = CASE
            WHEN LOWER(COALESCE(motivo,'')) LIKE '%venda%' THEN 'venda'
            WHEN delta > 0 THEN 'entrada'
            ELSE 'ajuste' END
         WHERE tipo IS NULL
    """)

    con.execute('CREATE INDEX IF NOT EXISTS ix_mov_tipo ON movimentos (tipo, criado_em)')

    # Historico anterior a esta versao: as pecas de cada baixa estao so nos
    # movimentos. Copia uma vez, para as telas passarem a ler de um lugar so.
    ja = con.execute("SELECT valor FROM config WHERE chave='baixas_itens_v1'").fetchone()
    if not ja:
        con.execute("""
            INSERT INTO baixas_itens (baixa_id, codigo, nome, quantidade, preco,
                                      valor, custo_unitario)
            SELECT m.baixa_id, m.codigo, m.nome, -m.delta, m.valor_unitario,
                   m.valor_total, m.custo_unitario
              FROM movimentos m
             WHERE m.baixa_id IS NOT NULL AND m.delta < 0
        """)
        # E o custo do cabecalho, que ate aqui era calculado no join.
        con.execute("""
            UPDATE baixas SET custo = COALESCE((
                SELECT SUM(COALESCE(i.custo_unitario, 0) * i.quantidade)
                  FROM baixas_itens i WHERE i.baixa_id = baixas.id), 0)
             WHERE COALESCE(custo, 0) = 0
        """)
        con.execute("INSERT INTO config (chave, valor) VALUES ('baixas_itens_v1', '1') "
                    "ON CONFLICT(chave) DO UPDATE SET valor='1'")

        # O historico de vendas desta maquina vai para a fila uma vez, para
        # as outras passarem a enxergar o caixa inteiro da loja e nao so o
        # que foi vendido depois da atualizacao. Reenviar baixa nao soma nada
        # -- a identidade e dela -- entao isto e seguro por construcao.
        con.execute('INSERT OR IGNORE INTO sync_baixas (baixa_id, quando) '
                    '  SELECT id, criado_em FROM baixas WHERE dispositivo IS NULL')

    # Movimento que veio de outro computador deixa de ser 'ajuste'. Enquanto
    # era, a venda do notebook aparecia no escritorio como peca ajustada.
    con.execute("UPDATE movimentos SET tipo='remoto' "
                " WHERE motivo IN ('movimento em outro computador', "
                "                  'peca apagada em outro computador', "
                "                  'cadastrada em outro computador')")

    con.commit()


def classificar(motivo, delta):
    """Tipo de um movimento que nao disse qual e o seu.

    Existe para o resto do app continuar chamando registrar_movimento como
    sempre chamou: quem nao passa tipo cai aqui e e classificado pelo texto,
    exatamente como o backfill classificou o passado.
    """
    texto = (motivo or '').lower()
    if 'venda' in texto:
        return 'venda'
    if (delta or 0) > 0:
        return 'entrada'
    return 'ajuste'


# ------------------------------------------------------------------ leitura
_PERIODOS = [
    ('hoje',   "date('now','localtime')",            'Hoje'),
    ('semana', "date('now','localtime','-6 days')",  'Ultimos 7 dias'),
    ('mes',    "date('now','localtime','-29 days')", 'Ultimos 30 dias'),
]


def _janela(con, desde_sql):
    """Os numeros de um periodo, calculados a partir das BAIXAS.

    Antes as unidades saiam dos movimentos e o dinheiro das baixas. Com uma
    maquina so, dava no mesmo. Com tres, nao: a venda feita no notebook chega
    aqui como mexida de estoque, sem saber que foi venda nem por quanto, e
    somar as duas fontes contaria a mesma venda duas vezes.

    Entao venda e lucro vem do cabecalho, que viaja inteiro e tem identidade
    propria. Dos movimentos ficam so as duas coisas que cabecalho nenhum
    conhece: o ajuste rapido (que nao gera baixa) e a venda do site (que
    chega sem valor).
    """
    # Do movimento ficam so o ajuste RAPIDO (o do popup e o da recontagem, que
    # nao geram baixa) e a venda do site (que chega sem valor). Ajuste com
    # baixa ja esta contado no cabecalho; somar os dois contaria duas vezes.
    mov = con.execute(
        "SELECT COALESCE(SUM(CASE WHEN tipo='ajuste' AND delta < 0 AND baixa_id IS NULL"
        "                         THEN -delta ELSE 0 END), 0) AS pecas_ajuste,"
        "       COALESCE(SUM(CASE WHEN tipo='venda' AND baixa_id IS NULL THEN -delta ELSE 0 END), 0) AS sem_valor"
        "  FROM movimentos WHERE criado_em >= " + desde_sql).fetchone()

    dinheiro = con.execute(
        "SELECT COALESCE(SUM(total), 0) AS valor, COUNT(*) AS quantas,"
        "       COALESCE(SUM(desconto), 0) AS desconto,"
        "       COALESCE(SUM(custo), 0) AS custo,"
        "       COALESCE(SUM(pecas), 0) AS pecas"
        "  FROM baixas WHERE tipo='venda' AND cancelada=0 AND criado_em >= " + desde_sql).fetchone()

    # Ajuste fechado como baixa, aqui ou em qualquer maquina.
    ajuste = con.execute(
        "SELECT COALESCE(SUM(pecas), 0) AS pecas"
        "  FROM baixas WHERE tipo='ajuste' AND cancelada=0 AND criado_em >= " + desde_sql).fetchone()

    # Peca vendida sem valor de compra no cadastro: o lucro dela aparece
    # inteiro, como se tivesse custado zero. Contar isso e o que permite a
    # tela avisar em vez de fingir certeza.
    c = con.execute(
        "SELECT COALESCE(SUM(CASE WHEN COALESCE(i.custo_unitario, 0) <= 0"
        "                         THEN i.quantidade ELSE 0 END), 0) AS pecas_sem_custo"
        "  FROM baixas_itens i JOIN baixas b ON b.id = i.baixa_id"
        " WHERE b.tipo='venda' AND b.cancelada = 0"
        "   AND b.criado_em >= " + desde_sql).fetchone()

    quantas = int(dinheiro['quantas'] or 0)
    valor = float(dinheiro['valor'] or 0)
    custo = float(dinheiro['custo'] or 0)
    lucro = valor - custo
    return {'valor': valor,
            'desconto': float(dinheiro['desconto'] or 0),
            'vendas': quantas,
            'ticket': (valor / quantas) if quantas else 0.0,
            'custo': custo,
            'lucro': lucro,
            'margem': (lucro / valor) if valor else 0.0,
            'pecas_custo_de_hoje': 0,
            'pecas_sem_custo': int(c['pecas_sem_custo'] or 0),
            'pecas_venda': int(dinheiro['pecas'] or 0),
            'pecas_ajuste': int(mov['pecas_ajuste'] or 0) + int(ajuste['pecas'] or 0),
            'sem_valor': int(mov['sem_valor'] or 0)}


def resumo(con):
    dados = {chave: _janela(con, sql) for chave, sql, _ in _PERIODOS}
    dados['rotulos'] = {chave: rot for chave, _, rot in _PERIODOS}

    # Ranking pelo bruto da linha (sem o desconto, que e da venda inteira e
    # nao teria como ser repartido de forma honesta entre as pecas). Sai dos
    # itens da baixa, entao conta o que foi vendido em qualquer computador.
    dados['top'] = [dict(r) for r in con.execute(
        "SELECT COALESCE(NULLIF(i.nome,''), i.codigo) AS nome, i.codigo,"
        "       SUM(i.quantidade) AS unidades, COALESCE(SUM(i.valor), 0) AS valor,"
        "       COALESCE(SUM(i.valor), 0)"
        "         - COALESCE(SUM(COALESCE(i.custo_unitario, 0) * i.quantidade), 0) AS lucro"
        "  FROM baixas_itens i JOIN baixas b ON b.id = i.baixa_id"
        " WHERE b.tipo='venda' AND b.cancelada = 0"
        "   AND b.criado_em >= date('now','localtime','-29 days')"
        " GROUP BY i.codigo ORDER BY valor DESC, unidades DESC LIMIT 8")]
    return dados


def listar(con, dias=30, tipo='', limite=200):
    where, params = ['1=1'], []
    if int(dias) > 0:
        where.append("b.criado_em >= date('now','localtime',?)")
        params.append('-%d days' % (int(dias) - 1))
    if tipo in ('venda', 'ajuste'):
        where.append('b.tipo = ?')
        params.append(tipo)
    params.append(int(limite))

    rows = con.execute(
        "SELECT b.*, (SELECT COUNT(*) FROM baixas_itens i WHERE i.baixa_id = b.id) AS itens"
        "  FROM baixas b WHERE " + ' AND '.join(where) +
        " ORDER BY b.criado_em DESC, b.id DESC LIMIT ?", params).fetchall()

    saida = []
    for r in rows:
        d = dict(r)
        d['motivo_rotulo'] = rotulo_motivo(d.get('motivo'))
        saida.append(d)
    return saida


def detalhe(con, baixa_id):
    cab = con.execute('SELECT * FROM baixas WHERE id = ?', (int(baixa_id),)).fetchone()
    if not cab:
        return None
    itens = [dict(r) for r in con.execute(
        'SELECT codigo, nome, quantidade, preco AS valor_unitario, '
        '       valor AS valor_total, custo_unitario, -quantidade AS delta '
        '  FROM baixas_itens WHERE baixa_id = ? ORDER BY id', (int(baixa_id),))]
    cab = dict(cab)
    cab['motivo_rotulo'] = rotulo_motivo(cab.get('motivo'))
    cab['itens'] = itens
    return cab


def motivos():
    return {'venda':  [{'chave': k, 'rotulo': r} for k, r in MOTIVOS_VENDA],
            'ajuste': [{'chave': k, 'rotulo': r} for k, r in MOTIVOS_AJUSTE]}
