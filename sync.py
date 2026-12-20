# -*- coding: utf-8 -*-
"""
Sincronizacao do bipador com a loja (Supabase).

COMO FUNCIONA
  Toda entrada e saida do estoque passa por registrar_movimento() no app.py.
  De la, cada movimento tambem entra numa FILA local (tabela sync_fila).
  Uma thread de fundo esvazia essa fila mandando lotes para a Edge Function
  estoque-sync, e na mesma viagem pergunta o que mudou no site sem ter vindo
  daqui -- as vendas online. Esses eventos voltam e sao aplicados no SQLite.

POR QUE FILA, E NAO CHAMADA DIRETA
  Loja sem internet nao pode parar de bipar. O movimento e gravado no SQLite
  na hora (o que importa), fica na fila, e sobe quando a rede voltar.

POR QUE DELTA, E NAO O TOTAL
  O site da baixa sozinho quando um pedido e pago. Se o app mandasse "sao 20
  unidades", ele apagaria a venda que o site acabou de registrar. Mandando
  "+1" / "-1" os dois escrevem no mesmo numero sem se atropelar.

POR QUE NAO DUPLICA
  Cada movimento vai com o id que tem aqui no SQLite. O servidor guarda os ids
  ja aplicados; reenviar o mesmo lote depois de um timeout nao da baixa duas
  vezes -- volta como "repetido".

ECO
  Movimento que veio do site NAO volta pra fila (sincronizar=False), senao o
  app devolveria pro site a baixa que o proprio site fez, em looping.

PRECO E O CONTRARIO DO ESTOQUE
  Estoque vai por delta porque os dois lados escrevem no mesmo numero. Preco
  nao: quem decide e o app, e o site so obedece. Entao preco vai por VALOR.

  Mas valor absoluto tem um perigo que delta nao tem -- a ultima maquina a
  falar vence. Com tres computadores, um que ficou semanas desligado
  reporia na loja o preco velho que ele tem guardado, e ninguem entenderia
  por que o preco "voltou sozinho".

  Por isso o app so manda preco que MUDOU aqui dentro: itens_bip.preco_sync
  guarda o ultimo valor que subiu com sucesso, e sai da maquina apenas a
  peca em que preco <> preco_sync. Maquina parada nao tem o que dizer, e
  fica calada. Na criacao da coluna, preco_sync nasce igual a preco: a
  atualizacao do app nao pode virar um despejo de precos de todo mundo ao
  mesmo tempo.

O CATALOGO E O TERCEIRO CANAL
  Estoque e preco falam com a LOJA. O catalogo nao: ele vai de um computador
  do Raul para os outros. Peca bipada no notebook do estoque tem que aparecer
  no PC do escritorio com nome, categoria, custo, preco, EAN e foto -- antes
  disto, cada maquina ia virando um catalogo diferente, e a peca nova era
  invisivel para as outras duas (o movimento dela tambem nao chegava: codigo
  sem produto na loja vira pendencia e sai da fila).

  A chave entre as maquinas e o CODIGO. O id do SQLite e local de cada uma e
  nao serve de identidade.

  Cadastro nao e delta: viaja a peca inteira, e quem vence num empate e o
  carimbo `atualizado_em`. Cadastro que chega mais velho que o guardado e
  ignorado, nos dois lados -- senao a maquina que passou duas semanas
  desligada reporia o cadastro velho so por ter ligado por ultimo.

  A QUANTIDADE e o caso delicado: ela viaja na linha, mas so e usada ao CRIAR
  uma peca que esta maquina ainda nao tem. Depois disso quem manda e o canal
  de movimentos, em delta. Aplicar quantidade absoluta a cada rodada apagaria
  a venda que a outra maquina acabou de registrar.

  EXCLUSAO VIAJA, e a razao e a mesma que rege todo o resto deste arquivo:

      faltar tudo bem, e menos prejuizo; ter VARIAS com numero maior e
      pessimo  -- decisao do Raul, 2026-10-03

  Estoque a menos custa uma venda perdida. Estoque a mais custa prometer peca
  que nao existe e descobrir na frente do cliente. Entao, na duvida, este
  canal erra para MENOS -- e apagar e sempre errar para menos.

  Apagou numa maquina, apaga nas outras. A linha nao some do servidor: vira
  lapide, senao a maquina que estava desligada nunca ficaria sabendo. Bipar o
  mesmo codigo de novo ressuscita a peca, porque isso e um ato humano e
  explicito; cadastro mais VELHO que a exclusao nao ressuscita nada.

APLICACAO E O CONTRARIO DE TUDO ISTO: A LOJA SABE PRIMEIRO
  "Em que carro essa peca serve" ja estava cadastrado em 173 das 344 pecas da
  loja, escrito pelo painel do site. Entao aqui o app CHEGA DEPOIS: ele puxa o
  que a loja sabe antes de escrever qualquer coisa, e so depois passa a mandar
  o que for editado no balcao.

  Por isso existem duas colunas: `aplicacoes` (NULL = ninguem olhou ainda) e
  `aplicacoes_sync` (a ultima lista que subiu). Sobe so a peca em que as duas
  diferem. Peca que o app nunca tocou nao manda nada -- e e isso que impede a
  atualizacao do app de varrer as aplicacoes que ja existem na loja.

A BAIXA TAMBEM VIAJA -- E E O DINHEIRO
  Estoque mexendo nas tres maquinas ja funcionava; o VALOR da venda, nao. O
  faturamento vivia so na maquina que vendeu, entao existiam tres caixas e
  nenhum deles era o caixa da loja.

  Agora a baixa sobe inteira: cabecalho (tipo, motivo, pecas, subtotal,
  desconto, total, custo) e itens. A identidade dela e (dispositivo,
  remota_id), porque o id do SQLite so e unico dentro de cada instalacao --
  a baixa 7 do notebook e a baixa 7 do escritorio sao coisas diferentes.

  Reenviar a mesma baixa nao soma de novo: o servidor guarda por essa chave e
  quem recebe procura por ela antes de inserir.

  Estorno viaja como mudanca da mesma linha (cancelada=1). Mas estornar so se
  faz na maquina que vendeu: e la que estao os movimentos que devolvem as
  pecas para a prateleira.
"""

import hashlib
import io
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid


INTERVALO_SEGUNDOS = 5        # respiro entre uma rodada e outra
INTERVALO_CATALOGO = 60       # cadastro nao tem a pressa do estoque
LOTE_MAXIMO        = 200      # movimentos por viagem
LOTE_CATALOGO      = 200      # pecas por viagem do catalogo
LOTE_BAIXAS        = 100      # vendas por viagem (cada uma leva os itens)
LOTE_APLICACOES    = 150      # pecas por viagem das aplicacoes
ESPERA_MAXIMA      = 300      # teto do recuo quando a rede esta fora (5 min)
TIMEOUT_HTTP       = 20


# ------------------------------------------------------------------ tabelas
def _coluna_preco_sync(con):
    """itens_bip.preco_sync: o ultimo preco que este PC conseguiu subir.

    Nasce igual ao preco atual, e isso e a parte importante. Se nascesse
    NULL, a primeira rodada depois da atualizacao mandaria a tabela de
    precos inteira de CADA maquina -- e a ultima a sincronizar decidiria o
    preco da loja, que e exatamente o que este desenho evita.
    """
    colunas = {r[1] for r in con.execute('PRAGMA table_info(itens_bip)')}
    if 'preco_sync' not in colunas:
        con.execute('ALTER TABLE itens_bip ADD COLUMN preco_sync REAL')
        con.execute('UPDATE itens_bip SET preco_sync = preco')
        con.commit()


# Os campos do cadastro que viajam. Quantidade esta fora desta lista de
# proposito: ela vem na linha, mas nao conta para a assinatura -- senao toda
# venda marcaria a peca como "cadastro mudou" e o catalogo inteiro subiria a
# cada bipada, sem nada de cadastro ter mudado.
CAMPOS_CATALOGO = ('nome', 'ean', 'codigo_peca', 'categoria', 'custo',
                   'custo_estimado', 'preco', 'preco_ml', 'tarifa_ml',
                   'minimo', 'foto', 'aplicacoes')


def _texto(v):
    return '' if v is None else str(v).strip()


def assinatura(linha):
    """Impressao digital do cadastro de uma peca.

    E o que responde "mudou alguma coisa desde a ultima subida?" sem precisar
    de uma coluna de controle por campo. Igual a guardada = nada a dizer.
    """
    partes = []
    for campo in CAMPOS_CATALOGO:
        v = linha[campo] if campo in linha.keys() else None
        if campo in ('custo', 'preco', 'preco_ml', 'tarifa_ml'):
            v = '' if v is None else '%.2f' % float(v or 0)
        elif campo in ('custo_estimado', 'minimo'):
            v = str(int(v or 0))
        partes.append(_texto(v))
    return hashlib.sha1('\x1f'.join(partes).encode('utf-8')).hexdigest()[:16]


def _coluna_catalogo_sync(con):
    """itens_bip.catalogo_sync: a assinatura do cadastro que ja subiu.

    Nasce NULL, e aqui isso e intencional -- o contrario do preco_sync. A
    primeira rodada depois da atualizacao PRECISA subir o catalogo inteiro:
    e assim que as outras maquinas ficam sabendo das pecas que so existem
    nesta. O despejo e inofensivo porque quem vence e o carimbo da peca, nao
    quem falou por ultimo.
    """
    colunas = {r[1] for r in con.execute('PRAGMA table_info(itens_bip)')}
    if 'catalogo_sync' not in colunas:
        con.execute('ALTER TABLE itens_bip ADD COLUMN catalogo_sync TEXT')
        con.commit()


def init_sync(con):
    """Cria as tabelas da sincronizacao. Idempotente."""
    _coluna_preco_sync(con)
    _coluna_catalogo_sync(con)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS sync_fila (
            movimento_id INTEGER PRIMARY KEY,
            tentativas   INTEGER NOT NULL DEFAULT 0,
            erro         TEXT,
            criado_em    TEXT
        );

        CREATE TABLE IF NOT EXISTS sync_estado (
            chave TEXT PRIMARY KEY,
            valor TEXT
        );

        CREATE TABLE IF NOT EXISTS sync_pendencias (
            codigo    TEXT PRIMARY KEY,
            visto_em  TEXT
        );

        /* Pecas apagadas aqui que ainda nao foram contadas as outras
           maquinas. E uma caixa de saida, igual a sync_fila: apagar sem
           internet nao pode se perder, e o aviso sobe quando a rede voltar. */
        CREATE TABLE IF NOT EXISTS sync_exclusoes (
            codigo  TEXT PRIMARY KEY,
            quando  TEXT
        );

        /* Codigos que acabaram de ser BIPADOS aqui. Serve para uma coisa so:
           dizer ao servidor que este cadastro pode ressuscitar uma peca
           apagada. Bipar e um ato humano com a peca na mao; subir um cadastro
           velho nao e, e nao pode trazer de volta o que o dono mandou apagar.

           Por que nao comparar o carimbo da exclusao com o do cadastro: o
           relogio do app tem precisao de MINUTO. Apagar e bipar de novo no
           mesmo minuto deixava a peca viva aqui e morta nas outras maquinas,
           em silencio -- que e o pior dos defeitos possiveis neste canal. */
        CREATE TABLE IF NOT EXISTS sync_recadastros (
            codigo  TEXT PRIMARY KEY,
            quando  TEXT
        );

        /* Baixas feitas (ou estornadas) aqui que os outros computadores ainda
           nao conhecem. Mesma ideia da sync_fila: vender sem internet nao
           pode se perder, e o valor sobe quando a rede voltar. */
        CREATE TABLE IF NOT EXISTS sync_baixas (
            baixa_id INTEGER PRIMARY KEY,
            quando   TEXT
        );
    """)
    con.commit()


def estado_ler(con, chave, padrao=None):
    row = con.execute('SELECT valor FROM sync_estado WHERE chave=?', (chave,)).fetchone()
    return row['valor'] if row else padrao


def estado_gravar(con, chave, valor):
    con.execute('INSERT INTO sync_estado (chave, valor) VALUES (?, ?) '
                'ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor',
                (chave, str(valor)))


def registrar_baixa(con, baixa_id, quando):
    """Poe uma baixa na fila para contar aos outros computadores."""
    con.execute('INSERT OR REPLACE INTO sync_baixas (baixa_id, quando) VALUES (?, ?)',
                (int(baixa_id), quando))


def registrar_recadastro(con, codigo, quando):
    """Anota que este codigo acabou de ser bipado, com a peca na mao.

    Tira o codigo da fila de exclusoes junto: apagar e bipar de novo antes de
    sincronizar e o dono mudando de ideia, nao duas ordens para cumprir.
    """
    codigo = (codigo or '').strip()
    if not codigo:
        return
    con.execute('DELETE FROM sync_exclusoes WHERE codigo=?', (codigo,))
    con.execute('INSERT OR REPLACE INTO sync_recadastros (codigo, quando) VALUES (?, ?)',
                (codigo, quando))


def registrar_exclusao(con, codigo, quando):
    """Anota que esta maquina apagou uma peca, para contar as outras."""
    codigo = (codigo or '').strip()
    if not codigo:
        return
    con.execute('INSERT OR REPLACE INTO sync_exclusoes (codigo, quando) VALUES (?, ?)',
                (codigo, quando))


def enfileirar(con, movimento_id, quando):
    """Poe um movimento na fila. Chamado de dentro de registrar_movimento."""
    con.execute('INSERT OR IGNORE INTO sync_fila (movimento_id, criado_em) VALUES (?, ?)',
                (movimento_id, quando))


def dispositivo(con):
    """Identificador estavel deste PC. O servidor usa junto com o id do
    movimento, que so e unico dentro de cada instalacao do app."""
    d = estado_ler(con, 'dispositivo')
    if not d:
        d = 'pc-' + uuid.uuid4().hex[:12]
        estado_gravar(con, 'dispositivo', d)
        con.commit()
    return d


# ------------------------------------------------------------ configuracao
def caminho_config(pasta):
    return os.path.join(pasta, 'sync.json')


def ler_config(pasta):
    """URL da funcao e token. Variavel de ambiente ganha do arquivo.

    O token NAO fica no cofre porque o cofre so abre com alguem digitando a
    senha mestra, e a sincronizacao precisa rodar sozinha quando o app abre.
    """
    cfg = {'url': '', 'token': '', 'ativo': False}

    caminho = caminho_config(pasta)
    if os.path.exists(caminho):
        try:
            with io.open(caminho, encoding='utf-8') as fh:
                cfg.update(json.load(fh))
        except Exception:
            pass

    cfg['url']   = os.environ.get('ESTOQUE_SYNC_URL',   cfg.get('url') or '')
    cfg['token'] = os.environ.get('ESTOQUE_SYNC_TOKEN', cfg.get('token') or '')
    cfg['ativo'] = bool(cfg.get('ativo')) and bool(cfg['url']) and bool(cfg['token'])
    return cfg


def gravar_config(pasta, url, token, ativo=True):
    with io.open(caminho_config(pasta), 'w', encoding='utf-8') as fh:
        fh.write(json.dumps({'url': url, 'token': token, 'ativo': bool(ativo)},
                            ensure_ascii=False, indent=2))
    return ler_config(pasta)


# -------------------------------------------------------------------- rede
def enviar(url, token, corpo):
    dados = json.dumps(corpo).encode('utf-8')
    req = urllib.request.Request(url, data=dados, method='POST')
    req.add_header('Content-Type', 'application/json')
    req.add_header('x-bipador-token', token)

    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=TIMEOUT_HTTP, context=ctx) as r:
        return json.loads(r.read().decode('utf-8'))


# ------------------------------------------------------------ o motor
class Sincronizador(threading.Thread):
    """Thread de fundo. Sobe a fila, baixa as vendas do site."""

    def __init__(self, conectar, pasta, registrar_movimento, agora):
        threading.Thread.__init__(self, daemon=True)
        self._conectar   = conectar
        self._pasta      = pasta
        self._registrar  = registrar_movimento
        self._agora      = agora
        self._parar      = threading.Event()
        self._espera     = INTERVALO_SEGUNDOS
        # 0 = nunca trocou catalogo nesta sessao, entao a primeira rodada
        # troca. E o que faz abrir o app ja trazer o que as outras maquinas
        # cadastraram enquanto ele estava fechado.
        self._catalogo_em = 0
        self.ultimo_erro = None
        self.ultima_vez  = None

    def parar(self):
        self._parar.set()

    def run(self):
        while not self._parar.is_set():
            self._parar.wait(self._espera)
            if self._parar.is_set():
                break
            try:
                houve = self.rodada()
                self._espera = INTERVALO_SEGUNDOS
                self.ultimo_erro = None
                if houve:
                    self.ultima_vez = self._agora()
            except Exception as e:
                # Rede fora ou servidor de mau humor: recua progressivamente
                # em vez de martelar. A fila nao se perde.
                self.ultimo_erro = str(e)
                self._espera = min(self._espera * 2, ESPERA_MAXIMA)

    # ---------------------------------------------------------------- ciclo
    def rodada(self, forcar_catalogo=False):
        cfg = ler_config(self._pasta)
        if not cfg['ativo']:
            return False

        con = self._conectar()
        try:
            init_sync(con)
            disp = dispositivo(con)

            # cursor ausente = este PC nunca sincronizou. Manda null, e o
            # servidor responde so com o ponto atual da fita, sem historico.
            # Reaplicar vendas antigas -- que o estoque local ja reflete --
            # derrubaria a contagem do balcao.
            bruto = estado_ler(con, 'cursor')
            cursor = int(bruto) if bruto is not None else None

            resposta = enviar(cfg['url'], cfg['token'], {
                'dispositivo': disp,
                'movimentos':  self._montar_lote(con),
                'cursor':      cursor,
            })

            if not resposta.get('ok'):
                raise RuntimeError(resposta.get('erro') or 'resposta sem ok')

            self._baixar_da_fila(con, resposta)
            self._anotar_pendencias(con, resposta)
            self._aplicar_eventos(con, resposta)
            self._subir_precos(con, cfg)
            self._trocar_aplicacoes(con, cfg)
            # Pagina de eventos cheia = esta maquina esta ATRASADA, ainda ha
            # estoque por receber. Nesse estado ela nao pode criar peca nova
            # pelo catalogo: a quantidade que vem na linha ja contem os
            # movimentos que ainda estao por chegar, e eles seriam somados por
            # cima. Preferir esperar e preferir faltar a sobrar.
            em_dia = len(resposta.get('eventos') or []) < 500
            # Catalogo por ultimo, depois dos eventos, e isso importa: evento
            # de peca que esta maquina ainda nao tem e descartado, e e o
            # catalogo que cria a peca logo em seguida ja com a quantidade
            # certa da maquina que a cadastrou. Na ordem inversa, a peca
            # nasceria e levaria o mesmo delta por cima, contando duas vezes.
            self._trocar_catalogo(con, cfg, disp, forcar_catalogo, em_dia)

            novo = resposta.get('cursor')
            estado_gravar(con, 'cursor', int(novo if novo is not None else (cursor or 0)))
            estado_gravar(con, 'ultima_sync', self._agora())
            con.commit()

            # Na primeira conexao a fila nao foi enviada (o servidor so deu o
            # ponto de partida). Ela sobe na proxima rodada, sem perda.
            return True
        finally:
            con.close()

    def _montar_lote(self, con):
        linhas = con.execute(
            'SELECT m.id, m.codigo, m.nome, m.delta '
            '  FROM sync_fila f JOIN movimentos m ON m.id = f.movimento_id '
            ' WHERE m.delta <> 0 AND COALESCE(m.codigo, "") <> "" '
            ' ORDER BY m.id LIMIT ?', (LOTE_MAXIMO,)).fetchall()

        lote = []
        for r in linhas:
            lote.append({
                'id':     r['id'],
                'codigo': (r['codigo'] or '').strip(),
                'delta':  r['delta'],
                'nome':   r['nome'] or '',
            })
        return lote

    # ---------------------------------------------------------------- preco
    def _subir_precos(self, con, cfg):
        """Manda para a loja os precos alterados aqui desde a ultima subida.

        Viagem separada de proposito: o lote de movimentos e uma transacao no
        servidor e nao se mistura com outra coisa. E, na maioria esmagadora
        das rodadas, nao ha preco nenhum para mandar -- entao esta chamada
        simplesmente nao acontece.
        """
        linhas = con.execute(
            'SELECT id, COALESCE(NULLIF(ean, ""), codigo) AS codigo, nome, preco '
            '  FROM itens_bip '
            ' WHERE COALESCE(preco, 0) > 0 '
            '   AND COALESCE(NULLIF(ean, ""), codigo) <> "" '
            '   AND (preco_sync IS NULL OR ABS(preco - preco_sync) > 0.004) '
            ' ORDER BY id LIMIT ?', (LOTE_MAXIMO,)).fetchall()
        if not linhas:
            return False

        precos = [{'codigo': (r['codigo'] or '').strip(),
                   'preco': round(float(r['preco'] or 0), 2),
                   'nome': r['nome'] or ''} for r in linhas]

        resposta = enviar(cfg['url'], cfg['token'], {'acao': 'precos', 'precos': precos})
        if not resposta.get('ok'):
            raise RuntimeError(resposta.get('erro') or 'resposta sem ok nos precos')

        # So marca como subido o que a loja confirmou ter aplicado. Codigo que
        # ela nao conhece continua marcado como pendente de subida: quando a
        # peca for cadastrada la, o preco vai junto sozinho.
        aplicados = set(str(c) for c in (resposta.get('aplicados') or []))
        for r in linhas:
            if str((r['codigo'] or '').strip()) in aplicados:
                con.execute('UPDATE itens_bip SET preco_sync = preco WHERE id = ?', (r['id'],))
        con.commit()
        return True

    # -------------------------------------------------------------- catalogo
    def _trocar_catalogo(self, con, cfg, disp, forcar=False, em_dia=True):
        """Manda o cadastro que mudou aqui e aplica o que mudou nas outras.

        Nao vai a cada rodada: cadastro nao tem a pressa do estoque, e dobrar
        o numero de chamadas so para perguntar "mudou algo?" de cinco em cinco
        segundos sai caro sem servir para nada. Quando ha o que mandar, vai na
        hora.
        """
        pendentes = self._catalogo_pendente(con)
        apagadas = [{'codigo': r['codigo'], 'quando': r['quando']}
                    for r in con.execute(
                        'SELECT codigo, quando FROM sync_exclusoes ORDER BY codigo LIMIT ?',
                        (LOTE_CATALOGO,))]
        baixas_novas = self._baixas_pendentes(con)
        vencido = (time.time() - self._catalogo_em) >= INTERVALO_CATALOGO
        if not (pendentes or apagadas or baixas_novas or vencido or forcar):
            return False

        bruto = estado_ler(con, 'cursor_catalogo')
        cursor = int(bruto) if bruto is not None else None
        # Cursor da quantidade: nulo quer dizer "nao me mande historico",
        # exatamente como no estoque da loja. Cadastro repetido e inofensivo;
        # delta repetido derruba a contagem do balcao.
        bruto_mov = estado_ler(con, 'cursor_movimentos')
        cursor_mov = int(bruto_mov) if bruto_mov is not None else None
        # A baixa e o contrario do movimento: cursor nulo QUER o historico.
        # Cabecalho repetido nao soma nada (a identidade e dele), e sem o
        # historico o caixa desta maquina comecaria zerado mesmo havendo
        # vendas feitas nas outras.
        bruto_bx = estado_ler(con, 'cursor_baixas')
        cursor_baixa = int(bruto_bx) if bruto_bx is not None else None

        resposta = enviar(cfg['url'], cfg['token'], {
            'acao':        'catalogo',
            'dispositivo': disp,
            'pecas':       [p['peca'] for p in pendentes],
            'exclusoes':   apagadas,
            'baixas':      baixas_novas,
            'cursor':      cursor,
            'cursor_mov':  cursor_mov,
            'cursor_baixa': cursor_baixa,
        })
        if not resposta.get('ok'):
            raise RuntimeError(resposta.get('erro') or 'resposta sem ok no catalogo')

        # So marca como subido o que o servidor confirmou ter processado.
        aplicados = set(str(c) for c in (resposta.get('aplicados') or []))
        for p in pendentes:
            if p['codigo'] in aplicados:
                con.execute('UPDATE itens_bip SET catalogo_sync=? WHERE id=?',
                            (p['assinatura'], p['id']))
        for codigo in (resposta.get('apagados') or []):
            con.execute('DELETE FROM sync_exclusoes WHERE codigo=?', (str(codigo),))
        for p in pendentes:
            if p['codigo'] in aplicados:
                con.execute('DELETE FROM sync_recadastros WHERE codigo=?', (p['codigo'],))
        for bid in (resposta.get('baixas_aplicadas') or []):
            con.execute('DELETE FROM sync_baixas WHERE baixa_id=?', (int(bid),))

        # Movimento primeiro, cadastro depois: o delta so vale para peca que
        # ja existe aqui, e a peca que nasce agora ja vem com a quantidade
        # certa da maquina que a cadastrou.
        self._aplicar_movimentos_bipador(con, resposta.get('movimentos') or [])

        # Ainda ha movimento por receber? Entao nao e hora de criar peca
        # nenhuma. Exclusao e edicao podem passar -- as duas erram para menos
        # ou nao mexem em quantidade; so o nascimento de peca e que pode
        # somar duas vezes.
        em_dia = em_dia and not resposta.get('pagina_mov_cheia')
        self._aplicar_catalogo(con, resposta.get('pecas') or [], em_dia)

        novo = resposta.get('cursor')
        # Segurou cadastro por estar atrasada? O cursor fica onde esta, senao
        # a peca que nao foi criada agora nunca mais seria oferecida.
        if novo is not None and em_dia:
            estado_gravar(con, 'cursor_catalogo', int(novo))
        novo_mov = resposta.get('cursor_mov')
        if novo_mov is not None:
            estado_gravar(con, 'cursor_movimentos', int(novo_mov))

        self._aplicar_baixas(con, resposta.get('baixas') or [])
        novo_bx = resposta.get('cursor_baixa')
        if novo_bx is not None:
            estado_gravar(con, 'cursor_baixas', int(novo_bx))
        estado_gravar(con, 'ultimo_catalogo', self._agora())
        con.commit()
        self._catalogo_em = time.time()
        return True

    def _baixas_pendentes(self, con):
        """As baixas que esta maquina ainda nao contou as outras."""
        # fetchall antes de mexer: apagar da sync_baixas no meio de um cursor
        # que le a propria sync_baixas e comportamento indefinido no SQLite.
        linhas = con.execute(
            'SELECT b.* FROM sync_baixas f JOIN baixas b ON b.id = f.baixa_id '
            ' ORDER BY b.id LIMIT ?', (LOTE_BAIXAS,)).fetchall()

        saida = []
        for r in linhas:
            if r['dispositivo']:
                # Veio de outra maquina: nao e desta a historia para contar.
                con.execute('DELETE FROM sync_baixas WHERE baixa_id=?', (r['id'],))
                continue
            itens = [{'codigo': i['codigo'], 'nome': i['nome'],
                      'quantidade': int(i['quantidade'] or 0),
                      'preco': None if i['preco'] is None else float(i['preco']),
                      'valor': None if i['valor'] is None else float(i['valor']),
                      'custo_unitario': None if i['custo_unitario'] is None
                                        else float(i['custo_unitario'])}
                     for i in con.execute(
                         'SELECT * FROM baixas_itens WHERE baixa_id=? ORDER BY id',
                         (r['id'],))]
            saida.append({
                'baixa_id':   r['id'],
                'tipo':       r['tipo'],
                'motivo':     r['motivo'],
                'observacao': r['observacao'],
                'origem':     r['origem'],
                'pecas':      int(r['pecas'] or 0),
                'subtotal':   float(r['subtotal'] or 0),
                'desconto':   float(r['desconto'] or 0),
                'total':      float(r['total'] or 0),
                'custo':      float(r['custo'] or 0),
                'cancelada':  bool(r['cancelada']),
                'criado_em':  r['criado_em'],
                'itens':      itens,
            })
        return saida

    def _aplicar_baixas(self, con, baixas):
        """Vendas e ajustes feitos nas outras maquinas entrando no caixa daqui.

        Nao mexe em estoque nenhum: o estoque daquela venda ja chegou pelo
        canal de movimentos. Aqui entra so o VALOR, que e o que nao viajava.
        """
        for b in baixas:
            disp = (b.get('dispositivo') or '').strip()
            remota = int(b.get('baixa_id') or 0)
            if not disp or not remota:
                continue

            atual = con.execute(
                'SELECT id, cancelada FROM baixas WHERE dispositivo=? AND remota_id=?',
                (disp, remota)).fetchone()

            cancelada = 1 if b.get('cancelada') else 0
            if atual is not None:
                # Ja conhecida: so o estorno pode mudar o que importa.
                if int(atual['cancelada'] or 0) != cancelada:
                    con.execute('UPDATE baixas SET cancelada=?, cancelada_em=? WHERE id=?',
                                (cancelada, self._agora(), atual['id']))
                continue

            cur = con.execute(
                'INSERT INTO baixas (tipo, motivo, observacao, origem, pecas, subtotal, '
                '                    desconto, total, custo, cancelada, cancelada_em, '
                '                    criado_em, dispositivo, remota_id) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (b.get('tipo') or 'venda', b.get('motivo'), b.get('observacao'),
                 b.get('origem') or 'aba', int(b.get('pecas') or 0),
                 float(b.get('subtotal') or 0), float(b.get('desconto') or 0),
                 float(b.get('total') or 0), float(b.get('custo') or 0),
                 cancelada, self._agora() if cancelada else None,
                 b.get('criado_em') or self._agora(), disp, remota))

            for i in (b.get('itens') or []):
                con.execute(
                    'INSERT INTO baixas_itens (baixa_id, codigo, nome, quantidade, '
                    '                          preco, valor, custo_unitario) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (cur.lastrowid, i.get('codigo'), i.get('nome'),
                     int(i.get('quantidade') or 0), i.get('preco'), i.get('valor'),
                     i.get('custo_unitario')))

    def _catalogo_pendente(self, con):
        """As pecas cujo cadastro mudou aqui desde a ultima subida.

        PECA COM MOVIMENTO NA FILA FICA DE FORA, e esta e a regra que impede o
        erro mais caro deste canal. A linha do catalogo leva a quantidade
        desta maquina, e a outra maquina usa esse numero ao CRIAR a peca. Se o
        cadastro subisse antes dos movimentos que formaram essa quantidade,
        eles chegariam depois pelo canal de estoque e seriam somados por cima
        do numero que ja os continha -- bipar 12 no notebook viraria 24 no PC.

        Esperando a fila esvaziar, todo movimento daquela peca ja esta no
        servidor quando o cadastro sobe. Quem nunca viu a peca comeca a ler o
        estoque a partir do topo da fita, entao recebe o cadastro com a
        quantidade certa e nenhum movimento velho em cima.
        """
        linhas = con.execute(
            'SELECT i.*, c.nome AS categoria FROM itens_bip i '
            '  JOIN categorias_bip c ON c.id = i.categoria_id '
            ' WHERE COALESCE(i.codigo, "") <> "" ORDER BY i.id').fetchall()

        esperando = {(r[0] or '').strip() for r in con.execute(
            'SELECT DISTINCT m.codigo FROM sync_fila f '
            '  JOIN movimentos m ON m.id = f.movimento_id')}

        revivem = {(r[0] or '').strip()
                   for r in con.execute('SELECT codigo FROM sync_recadastros')}

        saida = []
        for r in linhas:
            if (r['codigo'] or '').strip() in esperando:
                continue
            atual = assinatura(r)
            if atual == (r['catalogo_sync'] or ''):
                continue
            saida.append({
                'id': r['id'], 'codigo': (r['codigo'] or '').strip(),
                'assinatura': atual,
                'peca': {
                    'codigo':         (r['codigo'] or '').strip(),
                    'ean':            _texto(r['ean']),
                    'codigo_peca':    _texto(r['codigo_peca']),
                    'nome':           _texto(r['nome']),
                    'categoria':      _texto(r['categoria']),
                    'custo':          float(r['custo'] or 0),
                    'custo_estimado': bool(r['custo_estimado']),
                    'preco':          float(r['preco'] or 0),
                    'preco_ml':       float(r['preco_ml'] or 0),
                    'tarifa_ml':      None if r['tarifa_ml'] is None else float(r['tarifa_ml']),
                    'minimo':         int(r['minimo'] or 0),
                    'foto':           _texto(r['foto']),
                    'aplicacoes':     _texto(r['aplicacoes']),
                    'quantidade':     int(r['quantidade'] or 0),
                    'atualizado_em':  _texto(r['atualizado_em']) or _texto(r['criado_em']),
                    # So quem foi bipado agora tem licenca para ressuscitar
                    # uma peca apagada em outra maquina.
                    'reviver':        (r['codigo'] or '').strip() in revivem,
                },
            })
            if len(saida) >= LOTE_CATALOGO:
                break
        return saida

    def _categoria_garantir(self, con, nome):
        """A categoria da peca que chegou. Cria se esta maquina nao tiver.

        Casa pelo nome porque o id de categoria tambem e local. Sem nome, a
        peca vai para uma categoria coringa em vez de ser recusada: perder o
        cadastro por falta de gaveta seria pior.
        """
        nome = (nome or '').strip() or 'Recebidas de outro computador'
        r = con.execute('SELECT id FROM categorias_bip WHERE nome = ? COLLATE NOCASE',
                        (nome,)).fetchone()
        if r:
            return r['id']
        cur = con.execute('INSERT INTO categorias_bip (nome, criado_em) VALUES (?, ?)',
                          (nome, self._agora()))
        return cur.lastrowid

    def _aplicar_catalogo(self, con, pecas, em_dia=True):
        """Cadastro que veio das outras maquinas entrando neste SQLite.

        `em_dia=False` segura so o NASCIMENTO de peca: edicao e exclusao
        entram sempre, porque nenhuma das duas pode inflar estoque.
        """
        for p in pecas:
            codigo = (p.get('codigo') or '').strip()
            if not codigo:
                continue
            quando = (p.get('atualizado_em') or '').strip()

            item = con.execute(
                'SELECT * FROM itens_bip WHERE codigo = ? ORDER BY id LIMIT 1',
                (codigo,)).fetchone()

            if p.get('excluido'):
                self._apagar_peca(con, item, codigo)
                continue

            # Vazio vira NULL, nao string vazia: e assim que a peca nasce
            # quando e bipada aqui, e as duas maquinas tem que guardar a
            # mesma coisa -- senao a mesma peca parece diferente nas duas.
            campos = {
                'nome':           (p.get('nome') or '').strip(),
                'ean':            (p.get('ean') or '').strip() or None,
                'codigo_peca':    (p.get('codigo_peca') or '').strip() or None,
                'custo':          float(p.get('custo') or 0),
                'custo_estimado': 1 if p.get('custo_estimado') else 0,
                'preco':          float(p.get('preco') or 0),
                'preco_ml':       float(p.get('preco_ml') or 0),
                'tarifa_ml':      None if p.get('tarifa_ml') in (None, '') else float(p['tarifa_ml']),
                'minimo':         int(p.get('minimo') or 0),
                'foto':           (p.get('foto') or '').strip() or None,
                # Texto como veio: e o mesmo JSON que a loja guarda, e
                # reserializar aqui mudaria a assinatura a cada viagem.
                'aplicacoes':     (p.get('aplicacoes') or '').strip() or None,
            }

            if item is None:
                if not em_dia:
                    continue
                cid = self._categoria_garantir(con, p.get('categoria'))
                ordem = con.execute(
                    'SELECT COALESCE(MAX(ordem), 0) + 1 FROM itens_bip WHERE categoria_id = ?',
                    (cid,)).fetchone()[0]
                qtd = max(0, int(p.get('quantidade') or 0))

                cur = con.execute(
                    'INSERT INTO itens_bip (categoria_id, ordem, codigo, nome, ean, codigo_peca, '
                    '       custo, custo_estimado, preco, preco_ml, tarifa_ml, minimo, foto, '
                    '       aplicacoes, aplicacoes_sync, '
                    '       quantidade, criado_em, atualizado_em, preco_sync, catalogo_sync) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (cid, ordem, codigo, campos['nome'], campos['ean'], campos['codigo_peca'],
                     campos['custo'], campos['custo_estimado'], campos['preco'],
                     campos['preco_ml'], campos['tarifa_ml'], campos['minimo'], campos['foto'],
                     # aplicacoes_sync = aplicacoes: quem editou a lista ja a
                     # mandou para a loja. Esta maquina nao tem o que dizer.
                     campos['aplicacoes'], campos['aplicacoes'],
                     qtd, self._agora(), quando or self._agora(),
                     # preco_sync = preco: quem cadastrou a peca ja mandou o
                     # preco dela para a loja. Esta maquina nao tem nada a
                     # dizer sobre um preco que ela nao decidiu.
                     campos['preco'], None))

                # A quantidade entra como movimento para o historico nao ter
                # buraco -- sem eco (sincronizar=False): o delta desta peca ja
                # foi contado no computador que a bipou.
                if qtd:
                    self._registrar(con, cur.lastrowid, codigo, campos['nome'],
                                    qtd, qtd, 'cadastrada em outro computador',
                                    sincronizar=False, tipo='remoto')
                # catalogo_sync so depois do insert: a assinatura tem que ser
                # calculada sobre a linha como ela ficou aqui.
                self._marcar_assinatura(con, cur.lastrowid)
                continue

            # Peca que ja existe: so escreve se o que chegou for mais novo.
            # A quantidade NAO entra -- ela e do canal de movimentos.
            local = (item['atualizado_em'] or item['criado_em'] or '').strip()
            if quando and local and quando < local:
                continue

            con.execute(
                'UPDATE itens_bip SET nome=?, ean=?, codigo_peca=?, custo=?, custo_estimado=?, '
                '       preco=?, preco_ml=?, tarifa_ml=?, minimo=?, foto=COALESCE(?, foto), '
                '       aplicacoes=COALESCE(?, aplicacoes), '
                '       aplicacoes_sync=COALESCE(?, aplicacoes_sync), '
                '       preco_sync=?, atualizado_em=? WHERE id=?',
                (campos['nome'] or item['nome'], campos['ean'], campos['codigo_peca'],
                 campos['custo'], campos['custo_estimado'], campos['preco'],
                 campos['preco_ml'], campos['tarifa_ml'], campos['minimo'], campos['foto'],
                 campos['aplicacoes'], campos['aplicacoes'],
                 campos['preco'], quando or self._agora(), item['id']))
            self._marcar_assinatura(con, item['id'])

    def _aplicar_movimentos_bipador(self, con, movimentos):
        """Quantidade mexida em outra maquina, em peca que a loja nao tem.

        Peca que existe na loja nao passa por aqui: o delta dela ja viaja pelo
        caminho normal, pela propria loja. Esta fita e so para as que o site
        ainda nao conhece -- antes dela, metade do catalogo nunca conversava
        sobre quantidade entre os computadores.
        """
        for ev in movimentos:
            codigo = (ev.get('codigo') or '').strip()
            delta = int(ev.get('delta') or 0)
            if not codigo or delta == 0:
                continue

            item = con.execute(
                'SELECT id, nome, quantidade FROM itens_bip WHERE codigo=? '
                'ORDER BY id LIMIT 1', (codigo,)).fetchone()
            if item is None:
                continue          # o cadastro ainda nao chegou; chega e pronto

            saldo = max(0, (item['quantidade'] or 0) + delta)
            con.execute('UPDATE itens_bip SET quantidade=?, atualizado_em=? WHERE id=?',
                        (saldo, self._agora(), item['id']))
            # Entrada ou ajuste, nunca venda: se foi venda, ela ja foi contada
            # com o preco praticado no computador que a fez. Faturamento nao
            # pode ser contado duas vezes.
            self._registrar(con, item['id'], codigo, item['nome'], delta, saldo,
                            'movimento em outro computador', sincronizar=False,
                            tipo='remoto')

    def _apagar_peca(self, con, item, codigo):
        """Apaga aqui a peca que foi apagada em outra maquina.

        O movimento negativo fica no historico para o numero nao mudar sem
        explicacao, mas sem eco (sincronizar=False): a maquina que apagou ja
        zerou o estoque da loja, e mandar de novo descontaria duas vezes.
        """
        if item is None:
            return
        # Sempre registra, mesmo com a peca ja em zero: nesse caso as unidades
        # sairam antes, pelo canal de movimentos, e a linha com delta 0 e o
        # que explica no historico por que a peca deixou de existir. Linha
        # faltando e pergunta sem resposta tres meses depois.
        quantidade = int(item['quantidade'] or 0)
        self._registrar(con, item['id'], codigo, item['nome'],
                        -quantidade, 0, 'peca apagada em outro computador',
                        sincronizar=False, tipo='remoto')
        con.execute('DELETE FROM itens_bip WHERE codigo = ?', (codigo,))
        # A exclusao chegou de fora: nada a contar para ninguem. Se este
        # codigo estava na caixa de saida daqui, a viagem ja cumpriu o papel.
        con.execute('DELETE FROM sync_exclusoes WHERE codigo = ?', (codigo,))

    def _marcar_assinatura(self, con, item_id):
        """Guarda a assinatura da peca recem-aplicada.

        Sem isto a peca que acabou de chegar seria vista como "mudou aqui" na
        rodada seguinte e voltaria para o servidor -- as maquinas ficariam
        devolvendo cadastro uma para a outra para sempre.
        """
        r = con.execute(
            'SELECT i.*, c.nome AS categoria FROM itens_bip i '
            '  JOIN categorias_bip c ON c.id = i.categoria_id WHERE i.id = ?',
            (int(item_id),)).fetchone()
        if r:
            con.execute('UPDATE itens_bip SET catalogo_sync=? WHERE id=?',
                        (assinatura(r), int(item_id)))

    # --------------------------------------------------------- aplicacoes
    def _trocar_aplicacoes(self, con, cfg):
        """Puxa da loja o que ela ja sabe; manda o que foi editado aqui.

        Nesta ordem de proposito. Na primeira vez a maquina esta em branco, e
        se ela falasse antes de ouvir, mandaria 605 listas vazias por cima das
        173 que a loja ja tem.
        """
        baixou = self._baixar_aplicacoes(con, cfg)
        subiu = self._subir_aplicacoes(con, cfg)
        return baixou or subiu

    def _baixar_aplicacoes(self, con, cfg):
        """As pecas que nunca foram olhadas aqui perguntam a loja."""
        linhas = con.execute(
            'SELECT id, COALESCE(NULLIF(ean, ""), codigo) AS chave '
            '  FROM itens_bip '
            ' WHERE aplicacoes IS NULL '
            '   AND COALESCE(NULLIF(ean, ""), codigo) <> "" '
            ' ORDER BY id LIMIT ?', (LOTE_APLICACOES,)).fetchall()
        if not linhas:
            return False

        codigos = sorted({(r['chave'] or '').strip() for r in linhas if (r['chave'] or '').strip()})
        resposta = enviar(cfg['url'], cfg['token'], {'acao': 'aplicacoes_ler', 'codigos': codigos})
        if not resposta.get('ok'):
            raise RuntimeError(resposta.get('erro') or 'resposta sem ok nas aplicacoes')

        vindas = resposta.get('aplicacoes') or {}
        for r in linhas:
            chave = (r['chave'] or '').strip()
            lista = vindas.get(chave) or []
            texto = json.dumps(lista, ensure_ascii=False)
            # Grava tambem a lista VAZIA: e assim que a peca para de perguntar.
            # Sem isso, as 400 pecas sem aplicacao na loja seriam perguntadas
            # de novo a cada rodada, para sempre.
            con.execute('UPDATE itens_bip SET aplicacoes=?, aplicacoes_sync=? WHERE id=?',
                        (texto, texto, r['id']))
        con.commit()
        return True

    def _subir_aplicacoes(self, con, cfg):
        """Manda para a loja a aplicacao que mudou aqui desde a ultima subida."""
        linhas = con.execute(
            'SELECT id, COALESCE(NULLIF(ean, ""), codigo) AS chave, aplicacoes '
            '  FROM itens_bip '
            ' WHERE aplicacoes IS NOT NULL '
            '   AND COALESCE(NULLIF(ean, ""), codigo) <> "" '
            '   AND (aplicacoes_sync IS NULL OR aplicacoes <> aplicacoes_sync) '
            ' ORDER BY id LIMIT ?', (LOTE_APLICACOES,)).fetchall()
        if not linhas:
            return False

        pacote, visto = [], {}
        for r in linhas:
            chave = (r['chave'] or '').strip()
            try:
                lista = json.loads(r['aplicacoes'] or '[]')
            except (TypeError, ValueError):
                lista = []
            pacote.append({'codigo': chave, 'aplicacoes': lista})
            visto.setdefault(chave, []).append(r['id'])

        resposta = enviar(cfg['url'], cfg['token'],
                          {'acao': 'aplicacoes', 'aplicacoes': pacote})
        if not resposta.get('ok'):
            raise RuntimeError(resposta.get('erro') or 'resposta sem ok nas aplicacoes')

        # So marca como subido o que a loja confirmou. Codigo que ela nao
        # conhece continua pendente: o dia em que a peca for cadastrada la, a
        # aplicacao vai junto sozinha.
        aplicados = set(str(c) for c in (resposta.get('aplicados') or []))
        for chave, ids in visto.items():
            if chave in aplicados:
                for item_id in ids:
                    con.execute('UPDATE itens_bip SET aplicacoes_sync = aplicacoes '
                                ' WHERE id = ?', (item_id,))
        con.commit()
        return True

    def _baixar_da_fila(self, con, resposta):
        ids = list(resposta.get('aplicados') or []) + list(resposta.get('repetidos') or [])
        for mid in ids:
            con.execute('DELETE FROM sync_fila WHERE movimento_id=?', (int(mid),))

    def _anotar_pendencias(self, con, resposta):
        """Codigo que o site nao conhece: sai da fila (ja foi registrado la
        como pendencia) e fica anotado aqui pro app poder avisar."""
        for codigo in (resposta.get('pendentes') or []):
            con.execute('INSERT OR REPLACE INTO sync_pendencias (codigo, visto_em) VALUES (?, ?)',
                        (codigo, self._agora()))
            con.execute(
                'DELETE FROM sync_fila WHERE movimento_id IN '
                '(SELECT id FROM movimentos WHERE codigo = ?)', (codigo,))

    def _aplicar_eventos(self, con, resposta):
        """Mudancas que aconteceram no site (venda, ajuste no admin) entrando
        no estoque local. Vem como delta em unidades base."""
        for ev in (resposta.get('eventos') or []):
            codigo = (ev.get('codigo') or '').strip()
            delta  = int(ev.get('delta') or 0)
            if not codigo or delta == 0:
                continue

            item = con.execute(
                'SELECT id, nome, quantidade FROM itens_bip WHERE codigo=? '
                'ORDER BY id LIMIT 1', (codigo,)).fetchone()
            if not item:
                continue          # o site tem, o bipador nao: nada a fazer

            saldo = max(0, (item['quantidade'] or 0) + delta)
            con.execute('UPDATE itens_bip SET quantidade=?, atualizado_em=? WHERE id=?',
                        (saldo, self._agora(), item['id']))

            # De onde veio importa para quem le o historico depois. Com mais de
            # um computador, "bipador" ja nao quer dizer "eu" -- quer dizer a
            # outra maquina, e o movimento precisa dizer isso.
            origem = ev.get('origem')
            if origem == 'venda':
                motivo, tipo = 'venda no site', 'venda'
            elif origem == 'bipador':
                # O site nao conta o que a outra maquina estava fazendo -- so
                # que o estoque dela mudou. Entra como movimento de estoque,
                # nunca como faturamento: se foi venda, ela ja foi contada no
                # computador que a fez, com o preco que ele cobrou.
                # tipo='remoto': nao e venda nem ajuste DESTA maquina. O que
                # aquilo foi de verdade -- e por quanto -- chega na baixa, e
                # contar nos dois lugares contaria a mesma venda duas vezes.
                motivo = 'movimento em outro computador'
                tipo = 'remoto'
            else:
                motivo, tipo = 'ajuste no site', ('entrada' if delta > 0 else 'ajuste')
            # sincronizar=False: este movimento veio do site. Devolver pra fila
            # faria o app mandar de volta a baixa que o site ja fez.
            #
            # Venda do site entra com tipo='venda' e sem valor: o preco
            # praticado la nao viaja no evento. A aba Baixas mostra essas
            # unidades separadas, como "venda sem valor registrado", em vez de
            # chutar o preco do cadastro e inventar faturamento.
            self._registrar(con, item['id'], codigo, item['nome'],
                            delta, saldo, motivo, sincronizar=False, tipo=tipo)


# ----------------------------------------------------- conferir o catalogo
def conferir_catalogo(con, pasta, agora):
    """Pergunta ao site quais dos NOSSOS codigos ele nao tem produto.

    E uma pergunta, nao uma sincronizacao: nao mexe em estoque nenhum dos
    dois lados. Existe porque lista de pendencias vazia era ambigua -- podia
    ser "esta tudo cadastrado" ou "nunca conferi". Agora da pra saber.

    Manda os tres codigos de cada peca (o bipado, o EAN e o de fabrica),
    porque o site pode conhecer a peca por qualquer um deles.
    """
    cfg = ler_config(pasta)
    if not cfg['url'] or not cfg['token']:
        return {'ok': False, 'erro': 'sincronizacao ainda nao configurada'}

    init_sync(con)
    codigos, dono = [], {}
    for r in con.execute(
            'SELECT codigo, ean, codigo_peca FROM itens_bip '
            ' WHERE COALESCE(codigo,"") <> "" OR COALESCE(ean,"") <> "" '
            '    OR COALESCE(codigo_peca,"") <> ""'):
        for c in (r['codigo'], r['ean'], r['codigo_peca']):
            c = (c or '').strip()
            if c and c not in dono:
                dono[c] = (r['codigo'] or '').strip()
                codigos.append(c)

    if not codigos:
        return {'ok': True, 'conferidos': 0, 'faltando': [], 'quantos_faltam': 0}

    resposta = enviar(cfg['url'], cfg['token'], {'acao': 'conferir', 'codigos': codigos})
    if not resposta.get('ok'):
        return {'ok': False, 'erro': resposta.get('erro') or 'resposta sem ok'}

    # Uma peca so falta de verdade se NENHUM dos codigos dela foi encontrado.
    ausentes = set(resposta.get('faltando') or [])
    sem_produto = set()
    for r in con.execute('SELECT codigo, ean, codigo_peca FROM itens_bip'):
        seus = [(c or '').strip() for c in (r['codigo'], r['ean'], r['codigo_peca'])]
        seus = [c for c in seus if c]
        if seus and all(c in ausentes for c in seus):
            sem_produto.add((r['codigo'] or '').strip())

    con.execute('DELETE FROM sync_pendencias')
    for c in sem_produto:
        con.execute('INSERT OR REPLACE INTO sync_pendencias (codigo, visto_em) VALUES (?,?)',
                    (c, agora()))
    estado_gravar(con, 'ultima_conferencia', agora())
    con.commit()

    return {'ok': True, 'conferidos': len(codigos),
            'quantos_faltam': len(sem_produto), 'faltando': sorted(sem_produto)}


def _catalogo_a_subir(con):
    """Quantas pecas tem cadastro esperando para subir. So para a tela."""
    quantas = 0
    for r in con.execute(
            'SELECT i.*, c.nome AS categoria FROM itens_bip i '
            '  JOIN categorias_bip c ON c.id = i.categoria_id '
            ' WHERE COALESCE(i.codigo, "") <> ""'):
        if assinatura(r) != (r['catalogo_sync'] or ''):
            quantas += 1
    return quantas


# ------------------------------------------------------------------ status
def status(con, pasta):
    """Resumo pra tela de Ajustes do app."""
    init_sync(con)
    cfg = ler_config(pasta)
    fila = con.execute('SELECT COUNT(*) c FROM sync_fila').fetchone()['c']
    pend = con.execute('SELECT COUNT(*) c FROM sync_pendencias').fetchone()['c']
    return {
        'ativo':       cfg['ativo'],
        'configurado': bool(cfg['url'] and cfg['token']),
        'url':         cfg['url'],
        'na_fila':     fila,
        'pendencias':  pend,
        'ultima_sync': estado_ler(con, 'ultima_sync'),
        'dispositivo': estado_ler(con, 'dispositivo'),
        'catalogo_fila':   _catalogo_a_subir(con),
        'exclusoes_fila':  con.execute('SELECT COUNT(*) c FROM sync_exclusoes').fetchone()['c'],
        'baixas_fila':     con.execute('SELECT COUNT(*) c FROM sync_baixas').fetchone()['c'],
        'catalogo_total':  con.execute('SELECT COUNT(*) c FROM itens_bip').fetchone()['c'],
        'ultimo_catalogo': estado_ler(con, 'ultimo_catalogo'),
        # sem isto, pendencias=0 e ambiguo: "esta tudo cadastrado" ou
        # "nunca perguntei ao site"? A tela precisa saber a diferenca.
        'ultima_conferencia': estado_ler(con, 'ultima_conferencia'),
    }
