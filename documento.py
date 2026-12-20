# -*- coding: utf-8 -*-
"""
O documento do estoque: a lista inteira num arquivo que se leva embora.

PARA QUE SERVE
  O app mostra uma peca por vez, ou uma categoria por vez. Isso resolve o
  balcao e nao resolve a mesa: conferir o inventario, mandar a lista para o
  contador, levar para o fornecedor o que precisa repor, olhar tudo junto sem
  ficar clicando.

O QUE VAI DENTRO
  Codigo, nome, valor de compra, quantidade e em que carros a peca serve --
  nessa ordem, que e a ordem em que as perguntas aparecem. A categoria entra
  junto porque e ela que deixa a lista legivel quando tem 600 linhas.

  Preco de venda fica de fora de proposito: este documento e de ESTOQUE. Uma
  lista que mistura o que a peca custou com o que ela e vendida acaba na mao
  de quem nao devia ver uma das duas colunas.

DOIS FORMATOS, A MESMA TABELA
  .xlsx abre formatado, com filtro em cima e a primeira linha congelada -- e
  o que serve para trabalhar em cima. .csv e o que todo sistema le, inclusive
  o do contador. Nenhum dos dois e melhor; depende de quem vai receber.
"""

import csv
import datetime
import json
import os


COLUNAS = ['Codigo', 'EAN', 'Nome', 'Categoria', 'Valor de compra',
           'Quantidade', 'Total em custo', 'Aplicacoes', 'Descricao']

# Larguras em caracteres, medidas pelo conteudo real: codigo de barras tem 13
# digitos, nome de peca passa de 40, e aplicacao e um paragrafo.
LARGURAS = [16, 15, 42, 26, 15, 12, 15, 52, 52]


def _texto(v):
    return '' if v is None else str(v).strip()


def _aplicacoes_texto(bruto):
    """A lista de carros virando uma celula legivel.

    Uma linha por carro: "Chevrolet Onix 1.0 8V Flex (2012-2021)". Quem le
    isso esta procurando um carro na lista, nao lendo JSON.
    """
    try:
        lista = json.loads(bruto) if bruto else []
    except (TypeError, ValueError):
        return ''
    if not isinstance(lista, list):
        return ''

    linhas = []
    for a in lista:
        if not isinstance(a, dict):
            continue
        # Tudo por _texto: o ano vem como texto do app e como numero de
        # algumas fichas antigas da loja, e as duas formas chegam aqui.
        partes = [_texto(a.get('brand')), _texto(a.get('model')), _texto(a.get('version'))]
        texto = ' '.join(p for p in partes if p)
        ini, fim = _texto(a.get('year_start')), _texto(a.get('year_end'))
        if ini or fim:
            texto += ' (%s-%s)' % (ini or '?', fim or '?')
        litros = a.get('oil_liters')
        if litros:
            texto += ' · %s L' % str(litros).replace('.', ',')
        obs = _texto(a.get('notes'))
        if obs:
            texto += ' — ' + obs
        if texto.strip():
            linhas.append(texto.strip())
    return '\n'.join(linhas)


def linhas(con, com_estoque=False, categoria_id=None):
    """As pecas do documento, ja na ordem em que serao lidas.

    `com_estoque=True` corta quem esta zerado: para conferencia de prateleira,
    600 linhas das quais 200 nao existem mais e so trabalho a mais.
    """
    onde, params = ['1=1'], []
    if com_estoque:
        onde.append('COALESCE(i.quantidade, 0) > 0')
    if categoria_id:
        onde.append('i.categoria_id = ?')
        params.append(int(categoria_id))

    saida = []
    for r in con.execute(
            'SELECT i.codigo, i.ean, i.nome, i.custo, i.custo_estimado, i.quantidade, '
            '       i.aplicacoes, i.aplicacoes_texto, i.descricao, c.nome AS categoria '
            '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
            ' WHERE ' + ' AND '.join(onde) +
            ' ORDER BY c.nome COLLATE NOCASE, i.nome COLLATE NOCASE, i.codigo', params):
        custo = float(r['custo'] or 0)
        qtd = int(r['quantidade'] or 0)
        # str() antes de strip(): SQLite guarda o que recebeu, e codigo
        # bipado ja entrou como numero em linhas antigas. Sem isto o
        # documento inteiro falha por causa de uma peca de 2024.
        saida.append({
            'codigo': _texto(r['codigo']),
            'ean': _texto(r['ean']),
            'nome': _texto(r['nome']),
            'categoria': _texto(r['categoria']),
            'custo': custo,
            # Custo deduzido do preco antigo nao e custo: a coluna diz isso,
            # senao alguem soma a coluna inteira achando que pagou aquilo.
            'custo_estimado': bool(r['custo_estimado']),
            'quantidade': qtd,
            'total': custo * qtd,
            # O texto corrigido da planilha vale mais que a lista estruturada:
            # e dele que a busca por veiculo le, e ele e o que a pessoa revisou.
            'aplicacoes': _texto(r['aplicacoes_texto']) or _aplicacoes_texto(r['aplicacoes']),
            'descricao': _texto(r['descricao']),
        })
    return saida


def resumo(con, com_estoque=False, categoria_id=None):
    """Quantas pecas e quanto dinheiro o documento vai conter."""
    dados = linhas(con, com_estoque, categoria_id)
    return {
        'pecas': len(dados),
        'unidades': sum(d['quantidade'] for d in dados),
        'total': sum(d['total'] for d in dados),
        'com_aplicacao': sum(1 for d in dados if d['aplicacoes']),
        'sem_custo': sum(1 for d in dados if d['custo'] <= 0),
        'estimados': sum(1 for d in dados if d['custo_estimado']),
        'amostra': dados[:8],
    }


def _destino(pasta, extensao, categoria_nome=None):
    nome = 'estoque'
    if categoria_nome:
        limpo = ''.join(ch if ch.isalnum() else '-' for ch in categoria_nome.lower())
        nome += '-' + limpo.strip('-')[:40]
    nome += '_' + datetime.datetime.now().strftime('%Y-%m-%d_%H%M')
    destino = os.path.join(pasta, 'exportacoes', nome + extensao)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    return destino


def _celulas(d):
    custo = ('%.2f' % d['custo']) + (' (estimado)' if d['custo_estimado'] else '')
    return [d['codigo'], d['ean'], d['nome'], d['categoria'], custo,
            d['quantidade'], '%.2f' % d['total'], d['aplicacoes'], d['descricao']]


def gerar_csv(con, pasta, com_estoque=False, categoria_id=None, categoria_nome=None):
    dados = linhas(con, com_estoque, categoria_id)
    destino = _destino(pasta, '.csv', categoria_nome)
    # utf-8-sig e ';' porque quem abre isto e o Excel em portugues: sem o BOM
    # os acentos viram simbolo, e com virgula ele joga tudo numa coluna so.
    with open(destino, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow(COLUNAS)
        for d in dados:
            linha = _celulas(d)
            linha[4] = linha[4].replace('.', ',')
            linha[6] = linha[6].replace('.', ',')
            # No CSV a quebra de linha dentro da celula atrapalha mais do que
            # ajuda: vira ' | ', que continua legivel numa linha so.
            linha[7] = linha[7].replace('\n', ' | ')
            w.writerow(linha)
    return destino, len(dados)


def gerar_xlsx(con, pasta, com_estoque=False, categoria_id=None, categoria_nome=None):
    """A mesma tabela, formatada para trabalhar em cima dela.

    O openpyxl e importado aqui dentro, e nao no topo: quem so quer o CSV nao
    precisa pagar o tempo de carga dele.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    dados = linhas(con, com_estoque, categoria_id)
    destino = _destino(pasta, '.xlsx', categoria_nome)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Estoque'

    titulo = Font(bold=True, color='FFFFFF', size=10)
    fundo = PatternFill('solid', fgColor='1F1F23')
    borda = Border(bottom=Side(style='thin', color='D9D9D9'))

    ws.append(COLUNAS)
    for i, celula in enumerate(ws[1], start=1):
        celula.font = titulo
        celula.fill = fundo
        celula.alignment = Alignment(vertical='center')
        ws.column_dimensions[get_column_letter(i)].width = LARGURAS[i - 1]
    ws.row_dimensions[1].height = 22

    for d in dados:
        ws.append(_celulas(d))

    for linha_ws in ws.iter_rows(min_row=2):
        for c in linha_ws:
            c.border = borda
            c.alignment = Alignment(vertical='top', wrap_text=(c.column in (8, 9)))
        linha_ws[5].number_format = '#,##0.00'
        linha_ws[6].number_format = '#,##0'

    # Filtro em cima e primeira linha congelada: com 600 linhas, rolar sem
    # cabecalho a vista e adivinhar de que coluna e cada numero.
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = 'A1:%s%d' % (get_column_letter(len(COLUNAS)), len(dados) + 1)

    wb.save(destino)
    return destino, len(dados)
