# -*- coding: utf-8 -*-
"""
Lotes de compra, fotos das pecas e a fila de revisao do estoque.

POR QUE EXISTE
  O estoque cresceu bipando. Sabe-se QUANTO tem, mas nao de onde veio nem
  por quanto foi comprado -- entao nao da para saber a margem de nada. E sem
  foto, quem reconta na prateleira precisa adivinhar se a peca na mao e a
  mesma da tela.

O MODELO
  lotes    -- uma compra: nota, fornecedor, data
  compras  -- cada peca dentro daquele lote: quantidade e preco pago

  Guardar o historico completo (e nao so "o ultimo preco") e o que permite
  saber custo medio, margem real e de qual lote saiu o que esta na prateleira.
  Comprou a mesma peca tres vezes por precos diferentes? Estao la as tres.

REVISAO
  As 388 pecas que existiam antes disto nascem com revisado=0. Elas nao estao
  erradas -- so nunca foram conferidas com foto, lote e contagem na mao. A aba
  Checklist existe para zerar essa divida, uma peca por vez.
"""

import datetime
import os
from decimal import Decimal, ROUND_HALF_UP


# ---------------------------------------------------------------------------
# PRECIFICACAO
#
# Ninguem digita preco de venda no app. Digita-se o que a peca CUSTOU e saem
# dois precos: o da loja fisica e o do Mercado Livre. Sao ambientes com custos
# diferentes -- na loja quem come a margem e a maquininha; no Mercado Livre e
# a comissao mais a tarifa fixa por unidade -- entao o mesmo custo nao pode
# gerar o mesmo preco nos dois.
#
# A conta e uma divisao, nao uma multiplicacao. Custo x 1,25 NAO da 25% de
# margem: da 20%, e ainda antes das taxas. Dividir pelo que sobra do preco
# depois de tudo (1 - margem - impostos - taxa do canal) e o que garante que a
# margem pedida e a margem que fica no bolso.
#
#     loja           preco = custo / (1 - margem - imposto - fixos - frete - taxa)
#     Mercado Livre  preco = (custo + tarifa) / (1 - margem - imposto - fixos
#                                                - frete - comissao)
#
# Os numeros vivem em PADRAO e a tela de Ajustes grava por cima, em
# config['precificacao']. Mudou parametro, os precos das pecas de custo REAL
# sao refeitos; as de custo estimado ficam paradas, porque o preco delas e o
# preco velho da loja, nao um resultado desta conta.
# ---------------------------------------------------------------------------

import json
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING

PADRAO = {
    'margem': 0.25,          # o que se quer ganhar, calculado sobre o PRECO
    'imposto': 0.0,          # MEI nao paga imposto sobre a venda
    'custos_fixos': 0.0,     # aluguel, luz, diluidos no preco
    'frete': 0.0,            # frete de entrega embutido
    'taxas': {               # o que cada forma de pagamento come
        'pix': 0.0,
        'debito': 0.0137,
        'credito_vista': 0.0315,
        'credito_12x': 0.1240,
    },
    'forma_tabela': 'credito_vista',   # a forma que vira o preco de tabela
    'arredondamento': 0.10,            # sobe ate o proximo multiplo disto
    'ml': {
        'comissao': {'classico': 0.14, 'premium': 0.19},
        'plano': 'classico',
        'limite_tarifa': 79.0,   # abaixo disso o ML cobra tarifa fixa por unidade
    },
}

CHAVE_CFG = 'precificacao'
_CENTAVO = Decimal('0.01')


def _d(v):
    return Decimal(str(v if v is not None else 0))


def _fundir(base, novos):
    """Copia os valores de `novos` sobre `base`, respeitando os subgrupos."""
    for k, v in (novos or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _fundir(base[k], v)
        else:
            base[k] = v
    return base


def parametros(con=None):
    """Os parametros em uso: o padrao, com o que a loja mudou por cima."""
    cfg = json.loads(json.dumps(PADRAO))   # copia funda
    if con is None:
        return cfg
    row = con.execute('SELECT valor FROM config WHERE chave=?', (CHAVE_CFG,)).fetchone()
    if not row or not row[0]:
        return cfg
    try:
        return _fundir(cfg, json.loads(row[0]))
    except (TypeError, ValueError):
        return cfg


def salvar_parametros(con, novos):
    """Grava os parametros. Recusa o que deixaria a conta sem preco possivel."""
    cfg = _fundir(parametros(con), novos)
    if float(cfg.get('arredondamento') or 0) <= 0:
        cfg['arredondamento'] = 0.01
    for forma in cfg['taxas']:
        if _sobra(cfg, forma) <= 0:
            raise ValueError('Margem mais custos passam de 100%% na forma "%s". Revise.' % forma)
    for plano in cfg['ml']['comissao']:
        if _sobra_ml(cfg, plano) <= 0:
            raise ValueError('Margem mais comissao passam de 100%% no plano %s. Revise.' % plano)
    con.execute('INSERT INTO config (chave, valor) VALUES (?, ?) '
                'ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor',
                (CHAVE_CFG, json.dumps(cfg, ensure_ascii=False)))
    return cfg


def _custos(cfg):
    """O que sai do preco alem da margem e da taxa do canal."""
    return _d(cfg['imposto']) + _d(cfg['custos_fixos']) + _d(cfg['frete'])


def _sobra(cfg, forma=None):
    """A fatia do preco que sobra para o custo mais a margem, na loja."""
    forma = forma or cfg.get('forma_tabela') or 'credito_vista'
    return Decimal(1) - _d(cfg['margem']) - _custos(cfg) - _d(cfg['taxas'].get(forma, 0))


def _sobra_ml(cfg, plano=None):
    plano = plano or cfg['ml'].get('plano') or 'classico'
    return Decimal(1) - _d(cfg['margem']) - _custos(cfg) - _d(cfg['ml']['comissao'].get(plano, 0))


def _arredondar(valor, cfg):
    """Sobe ate o proximo degrau (R$ 0,10 por padrao). Nunca desce: arredondar
    para baixo comeria justamente a margem que a conta acabou de garantir."""
    passo = _d(cfg.get('arredondamento') or 0.01)
    if passo <= 0:
        passo = _CENTAVO
    degraus = (valor / passo).quantize(Decimal('1.000000'), ROUND_HALF_UP)
    return float((degraus.to_integral_value(ROUND_CEILING) * passo).quantize(_CENTAVO))


def preco_loja(custo, cfg=None, forma=None):
    """Preco de balcao para um custo, na forma de pagamento de tabela."""
    cfg = cfg or PADRAO
    custo = _d(custo)
    if custo <= 0:
        return 0.0
    sobra = _sobra(cfg, forma)
    if sobra <= 0:
        raise ValueError('Margem mais custos passam de 100%: revise os parametros')
    return _arredondar(custo / sobra, cfg)


def preco_ml(custo, cfg=None, tarifa=None, plano=None):
    """Preco no Mercado Livre. Devolve None enquanto a tarifa fixa da peca nao
    for preenchida: sem ela o preco sairia menor do que precisa ser.

    Acima do limite (R$ 79) o ML nao cobra tarifa fixa, entao a conta refaz
    sem ela; e o preco nunca cai abaixo do limite, senao a tarifa voltaria.
    """
    cfg = cfg or PADRAO
    custo = _d(custo)
    if custo <= 0:
        return 0.0
    if tarifa is None or str(tarifa).strip() == '':
        return None
    sobra = _sobra_ml(cfg, plano)
    if sobra <= 0:
        raise ValueError('Margem mais comissao passam de 100%: revise os parametros')
    limite = _d(cfg['ml']['limite_tarifa'])
    com_tarifa = _arredondar((custo + _d(tarifa)) / sobra, cfg)
    if _d(com_tarifa) < limite:
        return com_tarifa
    return max(float(limite), _arredondar(custo / sobra, cfg))


def margem_real(preco, custo, cfg=None, forma=None):
    """A margem que de fato fica, depois das taxas. E o numero que a tela
    mostra: o arredondamento costuma deixar um pouco acima da pedida."""
    cfg = cfg or PADRAO
    preco, custo = _d(preco), _d(custo)
    if preco <= 0:
        return None
    forma = forma or cfg.get('forma_tabela') or 'credito_vista'
    liquido = preco * (Decimal(1) - _custos(cfg) - _d(cfg['taxas'].get(forma, 0)))
    return float((liquido - custo) / preco)


def margem_real_ml(preco, custo, cfg=None, tarifa=0, plano=None):
    cfg = cfg or PADRAO
    preco, custo = _d(preco), _d(custo)
    if preco <= 0:
        return None
    plano = plano or cfg['ml'].get('plano') or 'classico'
    comissao = _d(cfg['ml']['comissao'].get(plano, 0))
    fixa = _d(tarifa) if preco < _d(cfg['ml']['limite_tarifa']) else Decimal(0)
    liquido = preco * (Decimal(1) - _custos(cfg) - comissao) - fixa
    return float((liquido - custo) / preco)


def custo_teorico(preco, cfg=None, forma=None):
    """O caminho inverso: quanto a peca teria custado para valer este preco.

    So serve para as pecas antigas, que tem preco de venda mas nunca tiveram
    o valor de compra anotado. E um chute educado, e fica marcado como tal
    (custo_estimado=1) ate alguem recomprar a peca e digitar o valor real.
    """
    cfg = cfg or PADRAO
    return float((_d(preco) * _sobra(cfg, forma)).quantize(_CENTAVO, ROUND_HALF_UP))


def precos_de(custo, cfg, tarifa=None, plano=None):
    """Os dois precos de uma vez, com as margens: o que a tela mostra."""
    loja = preco_loja(custo, cfg)
    ml = preco_ml(custo, cfg, tarifa, plano)
    return {
        'custo': float(custo or 0),
        'tarifa_ml': None if tarifa is None else float(tarifa),
        'loja': loja,
        'ml': ml,
        'margem_loja': margem_real(loja, custo, cfg),
        'margem_ml': None if ml is None else margem_real_ml(ml, custo, cfg, tarifa or 0, plano),
        'por_forma': {f: preco_loja(custo, cfg, f) for f in cfg['taxas']},
    }


def ler_valor(valor):
    """Le o que veio da tela: '12,50', '12.5', 12.5. Vazio = None (nao mexer)."""
    txt = str(valor if valor is not None else '').strip().replace(',', '.')
    if txt == '':
        return None
    n = float(txt)
    if n < 0:
        raise ValueError('valor de compra negativo')
    return n


def custo_mudou(atual, novo):
    """Se o valor digitado difere do guardado.

    A tela devolve o custo que ela mesma mostrou quando ninguem mexeu. Numa
    peca de custo estimado, recalcular o preco a partir desse custo
    arredondado poderia mover o preco em um centavo sem ninguem ter pedido
    -- e o preco antigo dessas pecas e justamente o que deve ficar parado.
    """
    if novo is None:
        return False
    return abs(float(novo) - float(atual['custo'] or 0)) > 0.004


def definir_custo(con, item_id, custo, agora, cfg=None, tarifa='manter'):
    """Grava o valor de compra real e refaz os dois precos.

    Unica porta de escrita de preco no app. O da loja sobe para o site sozinho
    pela sincronizacao (preco <> preco_sync); o do Mercado Livre fica so aqui,
    porque o site nao vende por la.

    `tarifa='manter'` reaproveita a tarifa fixa que a peca ja tem; passar um
    numero (ou None para limpar) grava a tarifa nova junto.
    """
    cfg = cfg or parametros(con)
    custo = max(0.0, float(custo or 0))
    if tarifa == 'manter':
        r = con.execute('SELECT tarifa_ml FROM itens_bip WHERE id=?', (int(item_id),)).fetchone()
        tarifa = None if r is None or r['tarifa_ml'] is None else float(r['tarifa_ml'])
    con.execute('UPDATE itens_bip SET custo=?, custo_estimado=0, preco=?, tarifa_ml=?, '
                '       preco_ml=?, atualizado_em=? WHERE id=?',
                (custo, preco_loja(custo, cfg), tarifa,
                 preco_ml(custo, cfg, tarifa) or 0, agora(), int(item_id)))


def definir_tarifa_ml(con, item_id, tarifa, agora, cfg=None):
    """Grava a tarifa fixa do anuncio e refaz so o preco do Mercado Livre.

    A tarifa vem do simulador do anuncio (depende de peso e medidas), entao e
    por peca. Sem ela o app mostra "preencher tarifa" em vez de um preco que
    sairia baixo demais.
    """
    cfg = cfg or parametros(con)
    r = con.execute('SELECT custo, custo_estimado FROM itens_bip WHERE id=?',
                    (int(item_id),)).fetchone()
    custo = float((r['custo'] if r else 0) or 0)
    novo = preco_ml(custo, cfg, tarifa) if not (r and r['custo_estimado']) else None
    con.execute('UPDATE itens_bip SET tarifa_ml=?, preco_ml=?, atualizado_em=? WHERE id=?',
                (None if tarifa is None else float(tarifa), novo or 0, agora(), int(item_id)))


def recalcular_precos(con, agora, cfg=None):
    """Refaz os precos de quem tem custo REAL. Roda quando os parametros mudam.

    Peca de custo estimado fica de fora de proposito: o preco dela e o preco
    que a loja ja praticava, e mudar a margem nao pode mexer nisso. Ela entra
    na conta no dia em que alguem digitar o valor de compra de verdade.
    """
    cfg = cfg or parametros(con)
    mudou = 0
    for r in con.execute('SELECT id, custo, tarifa_ml, preco, preco_ml FROM itens_bip '
                         ' WHERE COALESCE(custo,0) > 0 AND COALESCE(custo_estimado,0) = 0'):
        tarifa = None if r['tarifa_ml'] is None else float(r['tarifa_ml'])
        loja = preco_loja(r['custo'], cfg)
        ml = preco_ml(r['custo'], cfg, tarifa) or 0
        if abs(loja - float(r['preco'] or 0)) < 0.005 and abs(ml - float(r['preco_ml'] or 0)) < 0.005:
            continue
        con.execute('UPDATE itens_bip SET preco=?, preco_ml=?, atualizado_em=? WHERE id=?',
                    (loja, ml, agora(), r['id']))
        mudou += 1
    return mudou


def migrar_custo(con):
    """Da a cada peca antiga um valor de compra. Roda uma vez (app.py guarda).

    - Tem compra registrada: o custo e o preco pago na compra mais recente, e
      o preco de venda passa a sair da conta de precificacao.
    - So tem preco de venda: o preco fica EXATAMENTE como esta, e o custo e
      o teorico (preco / 1,30), marcado como estimado.
    - Sem nenhum dos dois: fica zerada, esperando o cadastro.
    """
    cfg = parametros(con)
    rel = {'pela_compra': 0, 'estimadas': 0, 'sem_valor': 0}
    for r in con.execute('SELECT id, preco FROM itens_bip').fetchall():
        ultima = con.execute(
            'SELECT preco_compra FROM compras WHERE item_id=? AND preco_compra > 0 '
            'ORDER BY id DESC LIMIT 1', (r['id'],)).fetchone()
        if ultima:
            custo = float(ultima['preco_compra'])
            con.execute('UPDATE itens_bip SET custo=?, custo_estimado=0, preco=? WHERE id=?',
                        (custo, preco_loja(custo, cfg), r['id']))
            rel['pela_compra'] += 1
        elif float(r['preco'] or 0) > 0:
            con.execute('UPDATE itens_bip SET custo=?, custo_estimado=1 WHERE id=?',
                        (custo_teorico(r['preco'], cfg), r['id']))
            rel['estimadas'] += 1
        else:
            rel['sem_valor'] += 1
    return rel


# O texto exato que o movimento de recontagem leva. Fica aqui, e nao solto em
# app.py, porque a lista de conferidas volta procurando por ele: se os dois
# lados escreverem o motivo com palavras diferentes, o ajuste some da tela.
MOTIVO_RECONTAGEM = 'recontagem no checklist'


def init_compras(con):
    """Cria as tabelas e colunas novas. Idempotente."""
    con.executescript("""
        CREATE TABLE IF NOT EXISTS lotes (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            nome       TEXT NOT NULL,
            fornecedor TEXT,
            data       TEXT,
            observacao TEXT,
            criado_em  TEXT
        );

        CREATE TABLE IF NOT EXISTS compras (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            lote_id      INTEGER NOT NULL REFERENCES lotes(id) ON DELETE CASCADE,
            item_id      INTEGER NOT NULL REFERENCES itens_bip(id) ON DELETE CASCADE,
            quantidade   INTEGER NOT NULL DEFAULT 1,
            preco_compra REAL    NOT NULL DEFAULT 0,
            criado_em    TEXT
        );

        CREATE INDEX IF NOT EXISTS ix_compras_item ON compras (item_id, id DESC);
        CREATE INDEX IF NOT EXISTS ix_compras_lote ON compras (lote_id);
    """)

    colunas = {r[1] for r in con.execute('PRAGMA table_info(itens_bip)')}
    if 'foto' not in colunas:
        con.execute('ALTER TABLE itens_bip ADD COLUMN foto TEXT')
    if 'revisado' not in colunas:
        # 0 para todas as pecas que ja existiam: elas nunca passaram por uma
        # conferencia com foto, lote e contagem na mao.
        con.execute('ALTER TABLE itens_bip ADD COLUMN revisado INTEGER DEFAULT 0')
    if 'revisado_em' not in colunas:
        con.execute('ALTER TABLE itens_bip ADD COLUMN revisado_em TEXT')
    if 'custo' not in colunas:
        # O valor de compra atual da peca -- de onde o preco de venda sai.
        # Quem preenche as linhas antigas e migrar_custo, uma vez.
        con.execute('ALTER TABLE itens_bip ADD COLUMN custo REAL DEFAULT 0')
    if 'custo_estimado' not in colunas:
        # 1 = custo deduzido do preco antigo, nao digitado por ninguem.
        con.execute('ALTER TABLE itens_bip ADD COLUMN custo_estimado INTEGER DEFAULT 0')
    if 'tarifa_ml' not in colunas:
        # Tarifa fixa por unidade do anuncio no Mercado Livre. NULL = ninguem
        # pegou ainda no simulador; sem ela o preco de la nao sai.
        con.execute('ALTER TABLE itens_bip ADD COLUMN tarifa_ml REAL')
    if 'preco_ml' not in colunas:
        # O preco do Mercado Livre. Fica so no app: o site nao vende por la.
        con.execute('ALTER TABLE itens_bip ADD COLUMN preco_ml REAL DEFAULT 0')
    if 'aplicacoes' not in colunas:
        # Em que carros a peca serve, no mesmo formato que a loja guarda
        # (lista JSON de {brand, model, version, year_start, year_end, notes,
        # oil_liters}). NULL quer dizer "ninguem olhou ainda" e e diferente de
        # [] -- que quer dizer "olhei, e nao serve em nada que eu saiba".
        # A diferenca importa: so a lista definida sobe para a loja, entao
        # atualizar o app nao varre as aplicacoes que ja existem la.
        con.execute('ALTER TABLE itens_bip ADD COLUMN aplicacoes TEXT')
    if 'aplicacoes_sync' not in colunas:
        # A ultima lista que subiu com sucesso. Mesma ideia do preco_sync:
        # sai desta maquina so a peca cuja lista MUDOU aqui dentro.
        con.execute('ALTER TABLE itens_bip ADD COLUMN aplicacoes_sync TEXT')
    if 'descricao' not in colunas:
        # Descricao curta: uma frase que diz para que serve a peca. Local --
        # nao viaja pelo catalogo, entao cada maquina a recebe da planilha.
        con.execute('ALTER TABLE itens_bip ADD COLUMN descricao TEXT')
    if 'ficha' not in colunas:
        # Ficha tecnica em texto livre (medidas, material, normas). Quase
        # sempre vazia: so aparece no popup quando alguem a preencheu.
        con.execute('ALTER TABLE itens_bip ADD COLUMN ficha TEXT')
    if 'aplicacoes_texto' not in colunas:
        # O mesmo "serve em que carros" da planilha corrigida, do jeito que a
        # pessoa escreve. A busca por veiculo le este texto E a lista
        # estruturada de `aplicacoes`; o que sobe para a loja continua sendo
        # so a lista, entao a loja nao recebe nada que alguem nao tenha pedido.
        con.execute('ALTER TABLE itens_bip ADD COLUMN aplicacoes_texto TEXT')
    con.commit()


# --------------------------------------------------------------- consultas
def vendas_recentes(con, item_id, dias=30):
    """Quantas unidades desta peca sairam por venda nos ultimos N dias.

    Le de movimentos, onde a venda do balcao e a venda do site convivem -- e,
    desde a sincronizacao entre maquinas, tambem as vendas feitas nos outros
    computadores. O delta de venda e negativo, entao inverte-se o sinal.

    O filtro e movimentos.tipo, nao mais o texto do motivo: desde a aba
    Baixas existe uma classificacao de verdade, e ela ja foi aplicada ao
    historico antigo. Procurar a palavra "venda" no texto contava tambem um
    ajuste cujo motivo por acaso citasse uma venda.
    """
    r = con.execute(
        "SELECT COALESCE(SUM(-delta), 0) AS un, COUNT(*) AS vezes "
        "  FROM movimentos "
        " WHERE item_id = ? AND delta < 0 AND tipo = 'venda' "
        "   AND criado_em >= date('now', ?)",
        (int(item_id), '-%d days' % int(dias))).fetchone()
    return {'unidades': r['un'] or 0, 'vezes': r['vezes'] or 0, 'dias': dias}


def historico_compras(con, item_id, limite=10):
    """As ultimas compras desta peca, da mais recente para a mais antiga."""
    return [dict(r) for r in con.execute(
        'SELECT c.id, c.quantidade, c.preco_compra, c.criado_em, '
        '       l.id AS lote_id, l.nome AS lote, l.fornecedor, l.data '
        '  FROM compras c JOIN lotes l ON l.id = c.lote_id '
        ' WHERE c.item_id = ? ORDER BY c.id DESC LIMIT ?',
        (int(item_id), int(limite)))]


def custo_medio(con, item_id):
    """Custo medio ponderado pela quantidade comprada.

    Media simples mentiria: comprar 1 unidade cara e 100 baratas nao faz o
    custo ser o meio do caminho.
    """
    r = con.execute(
        'SELECT COALESCE(SUM(preco_compra * quantidade), 0) AS total, '
        '       COALESCE(SUM(quantidade), 0) AS qtd '
        '  FROM compras WHERE item_id = ?', (int(item_id),)).fetchone()
    if not r['qtd']:
        return None
    return r['total'] / r['qtd']


def resumo_revisao(con):
    """Quantas pecas ainda esperam conferencia -- e quantas sairam hoje.

    O total geral anda devagar demais para servir de animo: numa tarde boa a
    barra sobe dois por cento. "Hoje" e o numero que mostra o trabalho da
    pessoa no dia em que ela esta.
    """
    r = con.execute("""
        SELECT COUNT(*) AS total,
               COALESCE(SUM(CASE WHEN COALESCE(revisado,0)=1 THEN 1 ELSE 0 END), 0) AS ok,
               COALESCE(SUM(CASE WHEN COALESCE(revisado,0)=1
                                  AND SUBSTR(COALESCE(revisado_em,''),1,10) = ?
                            THEN 1 ELSE 0 END), 0) AS hoje
          FROM itens_bip
    """, (datetime.date.today().isoformat(),)).fetchone()
    return {'total': r['total'], 'revisadas': r['ok'], 'hoje': r['hoje'],
            'pendentes': r['total'] - r['ok']}


def conferidas_recentes(con, limite=400):
    """As pecas ja conferidas, da ultima para tras.

    Existe porque conferir estoque e trabalho longo e sem memoria: no meio da
    prateleira a pessoa esquece se ja bipou aquela pastilha ha dez minutos e
    reconta de novo. A lista responde isso sem ela precisar procurar peca por
    peca.

    Junto vem o ajuste que a contagem provocou, que e o que separa "so
    confirmei" de "consertei um erro". So conta o movimento gravado a partir
    da hora da revisao -- ajuste velho, de antes, e outra historia.
    """
    return [dict(r) for r in con.execute("""
        SELECT i.id, i.codigo, i.ean, i.codigo_peca, i.nome, i.preco, i.custo,
               i.quantidade, i.foto, i.revisado_em, c.nome AS categoria,
               (SELECT m.delta FROM movimentos m
                 WHERE m.item_id = i.id AND m.motivo = ?
                   AND m.criado_em >= COALESCE(i.revisado_em, '')
                 ORDER BY m.id DESC LIMIT 1) AS ajuste
          FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id
         WHERE COALESCE(i.revisado, 0) = 1
         ORDER BY COALESCE(i.revisado_em, '') DESC, i.id DESC
         LIMIT ?
    """, (MOTIVO_RECONTAGEM, int(limite)))]


# ------------------------------------------------------------------ escrita
def marcar_revisado(con, item_id, agora):
    con.execute('UPDATE itens_bip SET revisado=1, revisado_em=? WHERE id=?',
                (agora(), int(item_id)))


def reabrir_revisao(con, item_id):
    """Devolve a peca para a fila de pendentes.

    Nao desfaz o ajuste de estoque de proposito: a contagem feita na mao
    aconteceu de verdade. O que se desfaz aqui e so o carimbo de "conferida",
    para a peca voltar a aparecer para quem for recontar.
    """
    con.execute('UPDATE itens_bip SET revisado=0, revisado_em=NULL WHERE id=?',
                (int(item_id),))


def lote_garantir(con, nome, fornecedor, data, agora):
    """Acha um lote pelo nome ou cria. Evita lote duplicado por digitacao."""
    nome = (nome or '').strip()
    if not nome:
        return None
    r = con.execute('SELECT id FROM lotes WHERE LOWER(nome)=LOWER(?)', (nome,)).fetchone()
    if r:
        return r[0]
    cur = con.execute(
        'INSERT INTO lotes (nome, fornecedor, data, criado_em) VALUES (?,?,?,?)',
        (nome, (fornecedor or '').strip() or None,
         (data or '').strip() or datetime.date.today().isoformat(), agora()))
    return cur.lastrowid


def registrar_compra(con, item_id, lote_id, quantidade, preco, agora):
    con.execute(
        'INSERT INTO compras (lote_id, item_id, quantidade, preco_compra, criado_em) '
        'VALUES (?,?,?,?,?)',
        (int(lote_id), int(item_id), max(1, int(quantidade or 1)),
         float(preco or 0), agora()))


# -------------------------------------------------------------------- foto
def nome_de_arquivo(codigo, original):
    """Nome estavel no Storage: o codigo da peca + a extensao.

    Estavel de proposito -- trocar a foto sobrescreve a anterior em vez de
    acumular lixo no bucket.
    """
    ext = os.path.splitext(original or '')[1].lower()
    if ext not in ('.jpg', '.jpeg', '.png', '.webp'):
        ext = '.jpg'
    seguro = ''.join(c if c.isalnum() or c in '-_' else '-'
                     for c in (codigo or 'sem-codigo'))
    return '%s%s' % (seguro, ext)
