# -*- coding: utf-8 -*-
"""
Importador de planilha: preenche nome/preco/categoria das pecas incompletas.

POR QUE EXISTE
  Depois de bipar, sobram pecas que o app conhece pelo codigo mas nao pelo
  nome. Digitar 130 nomes a mao e trabalho que a maquina pode adiantar: se
  o codigo aparece numa planilha que voce ja tem (exportacao do site, nota
  da distribuidora, modelo de marketplace), o nome vem de la.

REGRA DE OURO
  So preenche campo VAZIO. O que voce digitou nunca e sobrescrito por um
  arquivo -- se os dois discordam, quem manda e voce.

CASAMENTO POR CODIGO
  Tolera zero a esquerda: no app pode estar '0051866513001' e na planilha
  '51866513'. E a mesma peca -- o zero e enfeite de quem tentou fazer um
  codigo OEM parecer EAN.
"""

import csv
import io
import os
import re

import catalogo
import compras


# Nomes de coluna ja vistos nos arquivos reais e nos modelos de marketplace.
# A ordem importa: a primeira que existir no arquivo vence.
COLUNAS = {
    'nome':      ['nome', 'name', 'titulo', 'title', 'produto', 'descricao curta'],
    'preco':     ['preco', 'price', 'valor', 'preco venda', 'valor venda', 'preco de venda'],
    'categoria': ['categoria', 'category', 'category slug', 'categoria slug'],
    'codigos':   ['sku', 'codigo universal', 'ean', 'ean gtin', 'gtin', 'codigo',
                  'oem code', 'codigo oem', 'universal code', 'barcode',
                  'codigo de barras', 'codigo barras', 'referencia'],
}


def _mapa_cabecalho(cabecalho):
    return {catalogo.normalizar((c or '').replace('_', ' ')): c for c in cabecalho if c}


def _achar_coluna(cabecalho, candidatos):
    mapa = _mapa_cabecalho(cabecalho)
    for cand in candidatos:
        if cand in mapa:
            return mapa[cand]
    return None


def _achar_colunas_codigo(cabecalho):
    mapa = _mapa_cabecalho(cabecalho)
    return [mapa[c] for c in COLUNAS['codigos'] if c in mapa]


def ler_tabela(caminho):
    """Le CSV (separado por ; ou ,) ou XLSX e devolve lista de dicionarios.

    O separador e detectado sozinho: exportacao brasileira costuma usar ';',
    modelo de marketplace usa ','.
    """
    ext = os.path.splitext(caminho)[1].lower()

    if ext in ('.xlsx', '.xlsm'):
        import openpyxl
        wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
        linhas = []
        for ws in wb.worksheets:
            cab = None
            for row in ws.iter_rows(values_only=True):
                valores = ['' if v is None else str(v).strip() for v in row]
                if cab is None:
                    if sum(1 for v in valores if v) >= 2:
                        cab = valores
                    continue
                if any(valores):
                    linhas.append(dict(zip(cab, valores)))
        wb.close()
        return linhas

    with io.open(caminho, encoding='utf-8-sig', errors='replace', newline='') as fh:
        amostra = fh.read(4096)
        fh.seek(0)
        sep = ';' if amostra.count(';') > amostra.count(',') else ','
        return [dict(r) for r in csv.DictReader(fh, delimiter=sep)]


# Nomes que existem no arquivo mas nao dizem nada: "[IDENTIFICAR] Codigo 123",
# "SEM NOME", "A DEFINIR". Importar isso e pior que deixar vazio -- passa a
# parecer nome preenchido, sai da lista de pendencias e vai assim pro site.
PLACEHOLDER = re.compile(
    r'^\s*(\[|\()?\s*(identificar|sem nome|a definir|a identificar|verificar|'
    r'produto|item|peca|codigo)\b', re.I)


def _nome_util(nome):
    """True se o nome descreve mesmo a peca."""
    n = (nome or '').strip()
    if len(n) < 4:
        return False
    if PLACEHOLDER.match(catalogo.normalizar(n)):
        return False
    # so codigo, sem nenhuma palavra de verdade
    if not re.search(r'[A-Za-zÀ-ÿ]{3,}', re.sub(r'\b[A-Z0-9\-/.]{5,}\b', ' ', n)):
        return False
    return True


def _preco_de(texto):
    """'R$ 1.234,50' -> 1234.5 ; '89.99' -> 89.99 ; vazio -> 0."""
    bruto = re.sub(r'[^\d,.\-]', '', texto or '')
    if not bruto:
        return 0.0
    if ',' in bruto:                      # formato brasileiro
        bruto = bruto.replace('.', '').replace(',', '.')
    try:
        return float(bruto)
    except ValueError:
        return 0.0


def importar(con, caminho, agora, ensaio=True):
    """Preenche as pecas incompletas a partir do arquivo. Ensaio nao grava."""
    rel = {'arquivo': os.path.basename(caminho), 'linhas_arquivo': 0,
           'colunas': {}, 'casaram': 0, 'nome': 0, 'preco': 0, 'categoria': 0,
           'ja_completos': 0, 'sem_uso': 0, 'previa': [], 'ensaio': ensaio,
           'erro': None}

    try:
        linhas = ler_tabela(caminho)
    except Exception as e:
        rel['erro'] = 'nao consegui ler o arquivo: %s' % e
        return rel

    rel['linhas_arquivo'] = len(linhas)
    if not linhas:
        rel['erro'] = 'arquivo vazio'
        return rel

    cab = list(linhas[0].keys())
    col_nome = _achar_coluna(cab, COLUNAS['nome'])
    col_preco = _achar_coluna(cab, COLUNAS['preco'])
    cols_cod = _achar_colunas_codigo(cab)
    rel['colunas'] = {'nome': col_nome, 'preco': col_preco, 'codigos': cols_cod}

    if not cols_cod:
        rel['erro'] = ('nao achei coluna de codigo (procurei por %s)'
                       % ', '.join(COLUNAS['codigos'][:6]))
        return rel
    if not col_nome and not col_preco:
        rel['erro'] = 'o arquivo nao tem coluna de nome nem de preco'
        return rel

    # indexa o arquivo por todos os codigos que ele oferece
    fonte = {}
    for r in linhas:
        for c in cols_cod:
            v = (r.get(c) or '').strip()
            if v:
                fonte.setdefault(v, r)
                fonte.setdefault(v.lstrip('0'), r)

    itens = [dict(x) for x in con.execute(
        'SELECT id, codigo, ean, codigo_peca, nome, preco, categoria_id, quantidade '
        '  FROM itens_bip ORDER BY quantidade DESC, id')]

    id_por_slug = {r[1]: r[0] for r in con.execute(
        'SELECT id, slug FROM categorias_bip WHERE slug IS NOT NULL')}

    for it in itens:
        achou = None
        for c in (it['codigo'], it['ean'], it['codigo_peca']):
            c = (c or '').strip()
            if not c:
                continue
            achou = fonte.get(c) or fonte.get(c.lstrip('0'))
            if achou:
                break
        if not achou:
            continue

        rel['casaram'] += 1
        tem_nome = bool((it['nome'] or '').strip())
        tem_preco = bool(it['preco'])
        if tem_nome and tem_preco:
            rel['ja_completos'] += 1
            continue

        novo_nome = (achou.get(col_nome) or '').strip() if col_nome else ''
        novo_preco = _preco_de(achou.get(col_preco)) if col_preco else 0.0

        muda = {}
        if not tem_nome and novo_nome:
            if _nome_util(novo_nome):
                muda['nome'] = novo_nome
                rel['nome'] += 1
            else:
                rel.setdefault('placeholders', []).append(
                    {'codigo': it['ean'] or it['codigo_peca'] or it['codigo'],
                     'nome': novo_nome})
        if not tem_preco and novo_preco > 0:
            muda['preco'] = novo_preco
            rel['preco'] += 1

        # o nome que entrou alimenta o classificador: importar arruma a
        # categoria de brinde.
        # A categoria pode ainda nao existir no banco -- a migracao so cria as
        # que tiveram item. Ex.: "Iluminacao > Lampadas" so passa a existir
        # agora, quando as lampadas finalmente ganharam nome.
        nome_final = muda.get('nome') or it['nome'] or ''
        slug = catalogo.classificar(nome_final) if nome_final else None
        if slug:
            destino = id_por_slug.get(slug)
            if destino is None and not ensaio:
                cur = con.execute(
                    'INSERT INTO categorias_bip (nome, slug, criado_em) VALUES (?,?,?)',
                    (catalogo.NOME_POR_SLUG.get(slug, slug), slug, agora()))
                destino = id_por_slug[slug] = cur.lastrowid
                rel.setdefault('categorias_criadas', []).append(
                    catalogo.NOME_POR_SLUG.get(slug, slug))
            if destino != it['categoria_id']:
                if destino is not None:
                    muda['categoria_id'] = destino
                muda['_slug'] = slug
                rel['categoria'] += 1

        if not muda:
            rel['sem_uso'] += 1
            continue

        if len(rel['previa']) < 400:
            rel['previa'].append({
                'id': it['id'],
                'codigo': it['ean'] or it['codigo_peca'] or it['codigo'] or '',
                'quantidade': it['quantidade'],
                'nome_novo': muda.get('nome', ''),
                'preco_novo': muda.get('preco', 0),
                'categoria_nova': catalogo.NOME_POR_SLUG.get(muda.get('_slug'), ''),
            })

        if not ensaio:
            campos, valores = [], []
            for k in ('nome', 'preco', 'categoria_id'):
                if k in muda:
                    campos.append('%s=?' % k)
                    valores.append(muda[k])
            if 'preco' in muda:
                # Planilha traz preco de VENDA; o custo sai dele como estimado,
                # igual as pecas antigas (ver compras.custo_teorico).
                campos += ['custo=?', 'custo_estimado=1']
                valores.append(compras.custo_teorico(muda['preco'], compras.parametros(con)))
            campos.append('atualizado_em=?')
            valores.append(agora())
            valores.append(it['id'])
            con.execute('UPDATE itens_bip SET %s WHERE id=?' % ', '.join(campos), valores)

    return rel


# ====================================================== 6. exportar pro site
# Cabecalho exato que a tela de importacao do site espera. A ordem importa.
CABECALHO_SITE = [
    'sku', 'name', 'brand', 'ean_gtin', 'oem_code', 'universal_code', 'ncm',
    'category_slug', 'side', 'position', 'description', 'applications',
    'applications_json', 'cross_references_json', 'unit_label', 'dimensions',
    'image_url', 'active', 'stock', 'price',
]


def exportar_para_site(con, caminho, so_faltantes=True, ativo=False):
    """Gera o CSV que a tela de importacao do site le, criando os produtos.

    POR QUE ISTO EXISTE
      O app sabe ajustar estoque de produto que ja existe na loja, mas nunca
      soube CRIAR produto -- foi decisao consciente: nada entra na vitrine sem
      aprovacao. So que depois de voce preencher nome, preco e categoria, a
      peca esta pronta e continua fora do site. Este export fecha esse vao.

      A tela do site faz upsert por SKU: codigo que ja existe atualiza, codigo
      novo cria. Entao o mesmo arquivo serve para publicar o que falta e para
      corrigir o que ja esta la.

    ativo=False de proposito: produto sem foto e sem descricao nao deveria
    aparecer na loja. Ele entra desativado, voce completa no admin e publica.
    """
    import csv

    faltantes = set()
    if so_faltantes:
        try:
            faltantes = {r[0] for r in con.execute('SELECT codigo FROM sync_pendencias')}
        except Exception:
            faltantes = set()

    linhas = [dict(r) for r in con.execute(
        'SELECT i.codigo, i.ean, i.codigo_peca, i.nome, i.preco, i.quantidade, '
        '       c.slug AS categoria_slug '
        '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
        ' WHERE COALESCE(i.nome, "") <> "" AND COALESCE(i.preco, 0) > 0 '
        ' ORDER BY i.quantidade DESC, i.nome')]

    escolhidas, sem_categoria = [], 0
    for it in linhas:
        cod = (it['codigo'] or '').strip()
        if so_faltantes and cod not in faltantes:
            continue
        slug = it['categoria_slug'] or ''
        if slug == catalogo.SEM_CATEGORIA:
            sem_categoria += 1
            slug = ''
        escolhidas.append({
            'sku':            (it['ean'] or it['codigo_peca'] or cod).strip(),
            'name':           (it['nome'] or '').strip(),
            'brand':          '',
            'ean_gtin':       (it['ean'] or '').strip(),
            'oem_code':       (it['codigo_peca'] or '').strip(),
            'universal_code': '',
            'ncm':            '',
            'category_slug':  slug,
            'side':           '',
            'position':       '',
            'description':    '',
            'applications':   '',
            'applications_json':      '',
            'cross_references_json':  '',
            'unit_label':     '1 unidade',
            'dimensions':     '',
            'image_url':      '',
            'active':         'true' if ativo else 'false',
            'stock':          it['quantidade'] or 0,
            'price':          it['preco'] or 0,
        })

    with io.open(caminho, 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=CABECALHO_SITE)
        w.writeheader()
        for l in escolhidas:
            w.writerow(l)

    return {'arquivo': caminho, 'produtos': len(escolhidas),
            'unidades': sum(l['stock'] for l in escolhidas),
            'sem_categoria': sem_categoria, 'ativo': ativo}
