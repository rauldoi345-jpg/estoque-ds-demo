# -*- coding: utf-8 -*-
"""
Custos da empresa -- o dinheiro que SAI e nao e peca saindo da prateleira.

POR QUE EXISTE
  O app aprendeu a contar o que entra: venda, faturamento, lucro bruto. Mas
  lucro bruto nao paga boleto. Aluguel, pro-labore, imposto, a compra de peca
  no fornecedor, a chave de roda nova -- nada disso aparecia em lugar nenhum,
  e sem esse lado a conta do mes e so metade da conta.

  Faturar R$ 20.000 num mes de R$ 18.000 de custo e um resultado muito
  diferente de faturar os mesmos R$ 20.000 num mes de R$ 9.000. Ate aqui as
  duas situacoes eram o mesmo numero na tela.

O QUE E UM LANCAMENTO
  Uma conta a pagar, com data de vencimento e um estado: pago ou nao. Nao e
  um movimento de estoque nem uma baixa -- e dinheiro, so isso.

  A compra de peca aparece aqui como custo e tambem no modulo de compras,
  onde ela vira custo unitario da peca. Sao perguntas diferentes: "quanto eu
  gastei em outubro" e "quanto essa peca me custou". A mesma nota responde as
  duas, e cada uma precisa de um lugar.

AINDA NAO VIAJA ENTRE AS MAQUINAS
  De proposito. A forma deste modulo ainda vai mudar -- o Raul pediu o visual
  primeiro, para lapidar depois de ver funcionando -- e sincronizar um modelo
  que vai mudar e trocar schema em producao duas vezes. Quando a forma
  assentar, ele entra no mesmo canal das baixas, que ja resolve identidade
  entre maquinas (dispositivo + id local).
"""


# As categorias sao poucas de proposito: lista grande vira "outros" em todo
# lancamento, e ai nao classifica nada. A chave vai para o banco, o texto
# para a tela.
CATEGORIAS = [
    ('pecas',      'Compra de peças'),
    ('boleto',     'Boleto / fornecedor'),
    ('prolabore',  'Pró-labore'),
    ('salario',    'Salário e encargos'),
    ('aluguel',    'Aluguel'),
    ('contas',     'Água, luz, internet'),
    ('imposto',    'Imposto e taxa'),
    ('ferramenta', 'Ferramenta ou equipamento'),
    ('marketing',  'Marketing e anúncios'),
    ('outro',      'Outro'),
]

_ROTULOS = dict(CATEGORIAS)


def rotulo(chave):
    return _ROTULOS.get((chave or '').strip(), (chave or '').strip() or 'sem categoria')


def categorias():
    return [{'chave': k, 'rotulo': r} for k, r in CATEGORIAS]


def init_despesas(con):
    """Cria a tabela. Idempotente."""
    con.executescript("""
        CREATE TABLE IF NOT EXISTS despesas (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            descricao   TEXT NOT NULL,
            categoria   TEXT,
            valor       REAL NOT NULL DEFAULT 0,
            /* 'YYYY-MM-DD'. Texto, como o resto das datas do app: SQLite nao
               tem tipo de data e comparar texto nesse formato ja ordena. */
            vencimento  TEXT,
            pago        INTEGER NOT NULL DEFAULT 0,
            pago_em     TEXT,
            observacao  TEXT,
            criado_em   TEXT
        );

        CREATE INDEX IF NOT EXISTS ix_despesas_venc ON despesas (vencimento);
        CREATE INDEX IF NOT EXISTS ix_despesas_pago ON despesas (pago, vencimento);
    """)
    con.commit()


# ------------------------------------------------------------------ leitura
def resumo(con):
    """Os numeros do mes para o topo da tela de Saidas.

    'atrasado' e contado a parte de 'a pagar' porque sao dois problemas
    diferentes: um e planejamento, o outro e urgencia.
    """
    mes = con.execute("""
        SELECT COALESCE(SUM(CASE WHEN pago = 1 THEN valor ELSE 0 END), 0) AS pago,
               COALESCE(SUM(CASE WHEN pago = 0 THEN valor ELSE 0 END), 0) AS a_pagar,
               COUNT(*) AS lancamentos
          FROM despesas
         WHERE strftime('%Y-%m', COALESCE(vencimento, criado_em))
             = strftime('%Y-%m', date('now','localtime'))
    """).fetchone()

    atrasado = con.execute("""
        SELECT COALESCE(SUM(valor), 0) AS valor, COUNT(*) AS quantas
          FROM despesas
         WHERE pago = 0 AND COALESCE(vencimento, '') <> ''
           AND vencimento < date('now','localtime')
    """).fetchone()

    semana = con.execute("""
        SELECT COALESCE(SUM(valor), 0) AS valor, COUNT(*) AS quantas
          FROM despesas
         WHERE pago = 0 AND COALESCE(vencimento, '') <> ''
           AND vencimento >= date('now','localtime')
           AND vencimento <= date('now','localtime','+7 days')
    """).fetchone()

    por_categoria = [dict(r) for r in con.execute("""
        SELECT categoria, COALESCE(SUM(valor), 0) AS valor, COUNT(*) AS quantas
          FROM despesas
         WHERE strftime('%Y-%m', COALESCE(vencimento, criado_em))
             = strftime('%Y-%m', date('now','localtime'))
         GROUP BY categoria ORDER BY valor DESC
    """)]
    for c in por_categoria:
        c['rotulo'] = rotulo(c['categoria'])

    return {
        'mes_pago':       float(mes['pago'] or 0),
        'mes_a_pagar':    float(mes['a_pagar'] or 0),
        'mes_total':      float(mes['pago'] or 0) + float(mes['a_pagar'] or 0),
        'lancamentos':    int(mes['lancamentos'] or 0),
        'atrasado':       float(atrasado['valor'] or 0),
        'atrasadas':      int(atrasado['quantas'] or 0),
        'semana':         float(semana['valor'] or 0),
        'semana_quantas': int(semana['quantas'] or 0),
        'por_categoria':  por_categoria,
    }


def listar(con, filtro='', limite=300):
    """Os lancamentos, dos que vencem primeiro para os que vencem depois.

    Ordem de propósito: a tela de contas a pagar serve para saber o que
    apertar agora, e o que ja foi pago nao aperta ninguem.
    """
    where, params = ['1=1'], []
    if filtro == 'pagar':
        where.append('pago = 0')
    elif filtro == 'pagos':
        where.append('pago = 1')
    elif filtro == 'atrasadas':
        where.append("pago = 0 AND COALESCE(vencimento,'') <> '' "
                     "AND vencimento < date('now','localtime')")
    params.append(int(limite))

    linhas = []
    for r in con.execute(
            'SELECT * FROM despesas WHERE ' + ' AND '.join(where) +
            " ORDER BY pago, COALESCE(vencimento, '9999'), id DESC LIMIT ?", params):
        d = dict(r)
        d['categoria_rotulo'] = rotulo(d.get('categoria'))
        d['pago'] = bool(d.get('pago'))
        linhas.append(d)
    return linhas


# ------------------------------------------------------------------ escrita
def _valor(v):
    """Aceita '1.234,56', '1234.56' ou numero. Devolve float, nunca negativo."""
    if v is None or v == '':
        return 0.0
    if isinstance(v, (int, float)):
        return max(0.0, float(v))
    texto = str(v).strip().replace('R$', '').replace(' ', '')
    if ',' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    return max(0.0, float(texto))


def salvar(con, dados, agora, despesa_id=None):
    """Cria ou edita um lancamento. Devolve o id."""
    descricao = (dados.get('descricao') or '').strip()
    if not descricao:
        raise ValueError('Diga o que e esse custo.')
    valor = _valor(dados.get('valor'))
    if valor <= 0:
        raise ValueError('O valor precisa ser maior que zero.')

    categoria = (dados.get('categoria') or 'outro').strip()
    vencimento = (dados.get('vencimento') or '').strip() or None
    observacao = (dados.get('observacao') or '').strip() or None
    pago = 1 if dados.get('pago') else 0

    if despesa_id:
        atual = con.execute('SELECT pago, pago_em FROM despesas WHERE id=?',
                            (int(despesa_id),)).fetchone()
        if not atual:
            raise ValueError('Lancamento nao encontrado.')
        # So carimba a data de pagamento quando ele MUDA para pago: reeditar
        # um lancamento pago nao pode reescrever o dia em que foi pago.
        pago_em = atual['pago_em'] if int(atual['pago'] or 0) == pago else (agora() if pago else None)
        con.execute(
            'UPDATE despesas SET descricao=?, categoria=?, valor=?, vencimento=?, '
            '       pago=?, pago_em=?, observacao=? WHERE id=?',
            (descricao, categoria, valor, vencimento, pago, pago_em,
             observacao, int(despesa_id)))
        return int(despesa_id)

    cur = con.execute(
        'INSERT INTO despesas (descricao, categoria, valor, vencimento, pago, '
        '                      pago_em, observacao, criado_em) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (descricao, categoria, valor, vencimento, pago,
         agora() if pago else None, observacao, agora()))
    return cur.lastrowid


def marcar_pago(con, despesa_id, pago, agora):
    """O botao de um clique da lista. Vale nos dois sentidos."""
    pago = 1 if pago else 0
    con.execute('UPDATE despesas SET pago=?, pago_em=? WHERE id=?',
                (pago, agora() if pago else None, int(despesa_id)))


def excluir(con, despesa_id):
    con.execute('DELETE FROM despesas WHERE id=?', (int(despesa_id),))
