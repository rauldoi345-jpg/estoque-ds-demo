# -*- coding: utf-8 -*-
"""
Catalogo: codigos, categorias do site e classificacao por nome.

TRES PROBLEMAS RESOLVIDOS AQUI

1. EAN x codigo de peca
   Nem todo codigo bipado e EAN. Tem codigo de distribuidora (68279964AA),
   codigo de fabrica GM (93206675) e codigo Mopar preenchido com zeros pra
   parecer EAN (0051866513001 -- 13 digitos, mas reprova no verificador).
   Como EAN tem digito verificador, da pra saber com CERTEZA qual e qual,
   em vez de chutar por tamanho.

2. Categorias
   O app tinha 11 categorias planas, criadas na correria. O site tem uma
   arvore de 11 maes e 72 subcategorias. Aqui elas viram uma lista unica
   "Mae > Sub" -- fiel ao site, e um clique so pra escolher.

3. Classificacao
   Peca com nome quase sempre diz a que categoria pertence. "Filtro de ar
   MANN C1858/4" e filtro de motor; "Filtro ar cabine WEGA JFA 0429" e de
   cabine. Sao subcategorias diferentes, e o nome resolve.
"""

import re
import unicodedata


# ============================================================== 1. codigos
def ean_valido(codigo):
    """EAN-8/12/13/14 conferido pelo digito verificador (modulo 10).

    Nao e heuristica: ou o numero fecha a conta, ou nao e EAN.
    """
    c = (codigo or '').strip()
    if not c.isdigit() or len(c) not in (8, 12, 13, 14):
        return False
    d = [int(x) for x in c]
    corpo, verificador = d[:-1], d[-1]
    soma = 0
    for i, n in enumerate(reversed(corpo)):
        soma += n * (3 if i % 2 == 0 else 1)
    return (10 - soma % 10) % 10 == verificador


def separar_codigo(codigo):
    """Devolve (ean, codigo_peca) a partir do que foi bipado.

    O que passa no verificador e EAN. O resto e codigo de peca -- de
    fabrica, de distribuidora, ou aquele OEM com zeros na frente.
    """
    c = (codigo or '').strip()
    if not c:
        return ('', '')
    return (c, '') if ean_valido(c) else ('', c)


def normalizar(texto):
    """Sem acento, minusculo, espacos limpos -- para comparar nomes."""
    t = unicodedata.normalize('NFKD', (texto or ''))
    t = ''.join(ch for ch in t if not unicodedata.combining(ch))
    return re.sub(r'\s+', ' ', t.lower()).strip()


# =========================================================== 2. categorias
# Espelho da arvore do site (categories), achatada em "Mae > Sub".
# O slug e a ligacao: e por ele que o app conversa com o site.
CATEGORIAS_SITE = [
    ('acessorios',                'Acessorios'),
    ('sprays-aditivos',           'Acessorios > Sprays e Aditivos'),
    ('arrefecimento',             'Arrefecimento'),
    ('bombas-agua',               "Arrefecimento > Bombas d'Agua"),
    ('filtros-cabine',            'Arrefecimento > Filtros de Cabine'),
    ('mangueiras',                'Arrefecimento > Mangueiras'),
    ('radiadores',                'Arrefecimento > Radiadores'),
    ('reservatorios',             'Arrefecimento > Reservatorios'),
    ('valvulas-termostaticas',    'Arrefecimento > Valvulas Termostaticas'),
    ('ventoinhas',                'Arrefecimento > Ventoinhas'),
    ('carroceria',                'Carroceria'),
    ('fechaduras',                'Carroceria > Fechaduras'),
    ('macanetas',                 'Carroceria > Macanetas'),
    ('palhetas',                  'Carroceria > Palhetas'),
    ('para-choques',              'Carroceria > Para-choques'),
    ('retrovisores',              'Carroceria > Retrovisores'),
    ('vidros',                    'Carroceria > Vidros'),
    ('direcao',                   'Direcao'),
    ('barras-direcao',            'Direcao > Barras de Direcao'),
    ('bombas-hidraulicas',        'Direcao > Bombas Hidraulicas'),
    ('caixas-direcao',            'Direcao > Caixas de Direcao'),
    ('juntas-homocineticas',      'Direcao > Juntas Homocineticas'),
    ('terminais-direcao',         'Direcao > Terminais de Direcao'),
    ('eletrica',                  'Eletrica'),
    ('alternadores',              'Eletrica > Alternadores'),
    ('baterias',                  'Eletrica > Baterias'),
    ('chicotes',                  'Eletrica > Chicotes'),
    ('modulos',                   'Eletrica > Modulos'),
    ('motores-partida',           'Eletrica > Motores de Partida'),
    ('reles-fusiveis',            'Eletrica > Reles e Fusiveis'),
    ('sensores',                  'Eletrica > Sensores'),
    ('escapamento',               'Escapamento'),
    ('catalisadores',             'Escapamento > Catalisadores'),
    ('flexiveis-escapamento',     'Escapamento > Flexiveis de Escapamento'),
    ('silenciosos',               'Escapamento > Silenciosos'),
    ('sondas-lambda',             'Escapamento > Sondas Lambda'),
    ('tubos',                     'Escapamento > Tubos'),
    ('freios',                    'Freios'),
    ('cilindros-roda',            'Freios > Cilindros de Roda'),
    ('cilindros-mestre',          'Freios > Cilindros Mestre'),
    ('discos',                    'Freios > Discos'),
    ('flexiveis',                 'Freios > Flexiveis'),
    ('fluido-freio',              'Freios > Fluido de Freio'),
    ('lonas',                     'Freios > Lonas'),
    ('pastilhas',                 'Freios > Pastilhas'),
    ('sapatas',                   'Freios > Sapatas'),
    ('tambores',                  'Freios > Tambores'),
    ('iluminacao',                'Iluminacao'),
    ('farois',                    'Iluminacao > Farois'),
    ('farois-milha',              'Iluminacao > Farois de Milha'),
    ('lampadas',                  'Iluminacao > Lampadas'),
    ('lanternas',                 'Iluminacao > Lanternas'),
    ('leds',                      'Iluminacao > LEDs'),
    ('motor',                     'Motor'),
    ('bielas',                    'Motor > Bielas'),
    ('bombas-oleo',               'Motor > Bombas de Oleo'),
    ('bronzinas',                 'Motor > Bronzinas'),
    ('correias',                  'Motor > Correias'),
    ('distribuicao',              'Motor > Distribuicao'),
    ('filtros-ar',                'Motor > Filtros de Ar'),
    ('filtros-combustivel',       'Motor > Filtros de Combustivel'),
    ('filtros-oleo',              'Motor > Filtros de Oleo'),
    ('juntas',                    'Motor > Juntas'),
    ('oleos-motor',               'Motor > Oleos de Motor'),
    ('oleos-moto',                'Motor > Oleos de Motor > Oleos de Moto'),
    ('pistoes',                   'Motor > Pistoes'),
    ('valvulas',                  'Motor > Valvulas'),
    ('velas-ignicao',             'Motor > Velas de Ignicao'),
    ('suspensao',                 'Suspensao'),
    ('amortecedores',             'Suspensao > Amortecedores'),
    ('bandejas',                  'Suspensao > Bandejas'),
    ('bieletas',                  'Suspensao > Bieletas'),
    ('buchas',                    'Suspensao > Buchas'),
    ('coxins',                    'Suspensao > Coxins'),
    ('molas',                     'Suspensao > Molas'),
    ('pivos',                     'Suspensao > Pivos'),
    ('terminais',                 'Suspensao > Terminais'),
    ('transmissao',               'Transmissao'),
    ('cabos-cambio',              'Transmissao > Cabos de Cambio'),
    ('cruzetas',                  'Transmissao > Cruzetas'),
    ('kit-embreagem',             'Transmissao > Kit Embreagem'),
    ('rolamentos',                'Transmissao > Rolamentos'),
    ('semieixos',                 'Transmissao > Semieixos'),
]

NOME_POR_SLUG = dict(CATEGORIAS_SITE)

# Onde cai o que nao foi possivel classificar. Fica visivel de proposito:
# item sem categoria e trabalho pendente, nao deve sumir no meio do resto.
SEM_CATEGORIA = 'sem-categoria'


# ======================================================== 3. classificacao
# A ordem IMPORTA: a primeira regra que casar vence. Por isso "filtro de ar
# cabine" vem antes de "filtro de ar" -- senao todo filtro de cabine seria
# classificado como filtro de motor.
REGRAS = [
    # --- iluminacao vem PRIMEIRO, e nao por importancia: "lampada", "farol" e
    # "lanterna" sao palavras que nao deixam duvida nenhuma. Precisam ganhar
    # da regra de oleo monoviscoso mais abaixo, senao "Lampada H3 12V 55W" e
    # classificada como oleo -- o "55W" de watts vira "10W" de viscosidade.
    ('lampadas',              [r'lampada', r'\bh[1347]\b', r'\bhb[34]\b', r'\bh11\b',
                               r'\bp21\b', r'\bpy21w\b', r'\bwy5w\b', r'\bled\b']),
    ('lanternas',             [r'lanterna', r'luz de placa', r'plafonier', r'luz de teto']),
    ('farois-milha',          [r'\bfarol\b.{0,30}(milha|neblina|auxiliar)',
                               r'(milha|neblina|auxiliar).{0,30}\bfarol\b']),
    ('farois',                [r'\bfarol\b']),

    # --- filtros: os mais ambiguos, por isso primeiro e bem especificos
    ('filtros-cabine',        [r'\bar\s*[- ]?\s*condicionad', r'cabine', r'\bakx\b', r'\bcuk\b', r'\bjfa\b', r'\bacp\b', r'\bckf\b']),
    ('filtros-oleo',          [r'filtro.{0,12}\boleo\b', r'\bkit de filtro\b', r'\bwkl\b', r'\bwoe\b', r'\bpsl\b']),
    ('filtros-combustivel',   [r'filtro.{0,16}combusti', r'filtro.{0,12}gasolina', r'\bwcf\b', r'\bwgc\b']),
    ('filtros-ar',            [r'filtro.{0,8}\bar\b', r'\bfap\b', r'\bars\b', r'\barl\b']),

    # --- freios
    ('pastilhas',             [r'pastilha']),
    ('lonas',                 [r'\blona\b', r'sapata']),
    ('discos',                [r'disco de freio']),
    ('fluido-freio',          [r'fluido de freio', r'\bdot\s*[345]\b', r'\bdot[345]\b']),
    ('tambores',              [r'tambor de freio']),

    # --- motor
    ('velas-ignicao',         [r'\bvela\b', r'velas de ignicao', r'\bngk\b']),
    ('oleos-moto',            [r'\b2t\b', r'oleo.{0,14}\bmoto\b']),
    # 10W-40 (multiviscoso), 10W puro (monoviscoso), SAE 90, API SL, e as
    # marcas que so aparecem em oleo. "LUB" pega os lubrificantes soltos.
    ('oleos-motor',           [r'\b\d{1,2}w\s*-?\s*\d{2}\b', r'\b\d{1,2}w\b', r'\bsae\s*\d',
                               r'\bapi\s*(sl|sn|gl)', r'\brimula\b', r'\bhelix\b',
                               r'\badvance\b', r'\blub\b']),
    ('correias',              [r'correia']),

    # --- arrefecimento
    ('valvulas-termostaticas', [r'valvula termostatica', r'termostatic']),
    ('reservatorios',         [r'reservatorio']),
    ('radiadores',            [r'\bradiador\b(?!.*aditivo)']),
    ('mangueiras',            [r'mangueira']),
    ('bombas-agua',           [r"bomba d'?\s*agua", r'bomba de agua']),

    # --- aditivos: radiador vai pra arrefecimento, o resto e acessorio
    ('arrefecimento',         [r'aditivo.{0,20}(radiador|arrefec)', r'\bparaflu\b', r'\bcolant\b',
                               r'agua desmi', r'agua desminerali']),
    ('sprays-aditivos',       [r'aditivo', r'\bspray\b', r'silicone', r'desengripante',
                               r'pretinho', r'shampoo', r'lava.{0,10}auto', r'lava.?parabrisa',
                               r'condicionador de metais', r'reparador de pneu']),

    # --- carroceria / eletrica / transmissao / direcao
    ('macanetas',             [r'macaneta']),
    ('fechaduras',            [r'fechadura']),
    # Botao/comando de vidro eletrico e componente ELETRICO -- quem opera o
    # vidro, nao o vidro. Precisa vir antes da regra de 'vidros', que fica
    # para o vidro em si (porta, para-brisa).
    ('eletrica',              [r'botao de vidro', r'comando de vidro', r'chave de vidro',
                               r'interruptor', r'botao de (luz|farol|seta|pisca)']),
    ('vidros',                [r'\bvidro\b']),
    ('palhetas',              [r'palheta']),
    ('sensores',              [r'sensor']),
    ('modulos',               [r'\bmodulo\b']),
    ('baterias',              [r'\bbateria\b']),
    ('kit-embreagem',         [r'embreagem']),
    ('rolamentos',            [r'rolamento']),
    ('transmissao',           [r'transmissao', r'\bgl-?[45]\b', r'\bcambio\b']),
    ('direcao',               [r'oleo de direcao', r'direcao hidraulica']),
    ('terminais-direcao',     [r'terminal de direcao']),
    ('amortecedores',         [r'amortecedor']),
    ('coxins',                [r'\bcoxim\b']),
    ('bieletas',              [r'bieleta']),
    ('pivos',                 [r'\bpivo\b']),
    ('acessorios',            [r'triangulo', r'\bmacaco\b', r'chave de roda']),
]

REGRAS_COMPILADAS = [(slug, [re.compile(p) for p in padroes]) for slug, padroes in REGRAS]


def classificar(nome):
    """Nome da peca -> slug da categoria do site. None se nao der pra dizer.

    Prefere errar para o lado de nao classificar: item sem categoria aparece
    na aba de pendencias e voce resolve. Item na categoria errada some no meio
    dos certos e ninguem percebe.
    """
    n = normalizar(nome)
    if not n:
        return None
    for slug, padroes in REGRAS_COMPILADAS:
        for p in padroes:
            if p.search(n):
                return slug
    return None


def explicar(nome):
    """Mesma coisa, mas dizendo qual regra pegou -- util pra conferir."""
    n = normalizar(nome)
    if not n:
        return (None, None)
    for slug, padroes in REGRAS_COMPILADAS:
        for p in padroes:
            m = p.search(n)
            if m:
                return (slug, m.group(0))
    return (None, None)


# ========================================================== 4. a migracao
def _melhor(valores):
    """Escolhe o nome mais informativo entre as linhas do mesmo codigo."""
    validos = [v for v in valores if (v or '').strip()]
    return max(validos, key=len) if validos else ''


def migrar(con, agora, ensaio=True):
    """Leva o banco antigo para o modelo novo. Idempotente e com ensaio.

    A CHAVE E O CODIGO, NAO A LINHA
      O banco tinha a mesma peca em duas linhas: uma nomeada na categoria
      certa, outra anonima em "variados" -- a mesma peca bipada em ocasioes
      diferentes. Agrupando por codigo, a linha anonima herda nome e preco
      da irma, as quantidades somam, e some uma duplicata que ninguem
      tinha percebido.

    O QUE FAZ
      1. Cria as colunas ean e codigo_peca, e o slug nas categorias.
      2. Separa o codigo bipado: passou no digito verificador vira ean,
         senao vira codigo_peca.
      3. Junta as linhas do mesmo codigo (soma quantidade, herda nome/preco).
      4. Classifica pelo nome resultante e move para a categoria do site.
         Sem nome nenhum -> 'sem-categoria', que e trabalho pendente e
         precisa ficar visivel, nao escondido no meio dos outros.
      5. Apaga as categorias antigas que ficaram vazias.

    ensaio=True nao grava nada -- so devolve o relatorio do que faria.
    """
    rel = {'colunas': [], 'categorias_criadas': 0, 'itens_movidos': 0,
           'fundidos': 0, 'herdaram_nome': 0, 'unidades_antes': 0,
           'unidades_depois': 0, 'por_categoria': {}, 'sem_categoria': 0,
           'ean': 0, 'codigo_peca': 0, 'categorias_removidas': [],
           'ensaio': ensaio, 'exemplos_heranca': []}

    cols = {r[1] for r in con.execute('PRAGMA table_info(itens_bip)')}
    for nome, tipo in (('ean', 'TEXT'), ('codigo_peca', 'TEXT')):
        if nome not in cols:
            rel['colunas'].append(nome)
            if not ensaio:
                con.execute('ALTER TABLE itens_bip ADD COLUMN %s %s' % (nome, tipo))

    colsc = {r[1] for r in con.execute('PRAGMA table_info(categorias_bip)')}
    if 'slug' not in colsc:
        rel['colunas'].append('categorias.slug')
        if not ensaio:
            con.execute('ALTER TABLE categorias_bip ADD COLUMN slug TEXT')

    itens = [dict(r) for r in con.execute(
        'SELECT id, categoria_id, codigo, nome, preco, quantidade, minimo '
        '  FROM itens_bip ORDER BY id')]
    rel['unidades_antes'] = sum(i['quantidade'] or 0 for i in itens)

    # --- agrupa por codigo: e a MESMA peca, mesmo em linhas separadas
    grupos = {}
    for it in itens:
        grupos.setdefault((it['codigo'] or '').strip(), []).append(it)

    plano = []
    for codigo, linhas in grupos.items():
        nome = _melhor([l['nome'] for l in linhas])
        precos = [l['preco'] for l in linhas if l['preco']]
        minimos = [l['minimo'] for l in linhas if l.get('minimo')]
        anonimas = [l for l in linhas if not (l['nome'] or '').strip()]

        if len(linhas) > 1:
            rel['fundidos'] += len(linhas) - 1
            if nome and anonimas:
                rel['herdaram_nome'] += 1
                if len(rel['exemplos_heranca']) < 8:
                    rel['exemplos_heranca'].append(
                        {'codigo': codigo, 'nome': nome,
                         'unidades': sum(a['quantidade'] or 0 for a in anonimas)})

        ean, cp = separar_codigo(codigo)
        if ean:
            rel['ean'] += 1
        elif cp:
            rel['codigo_peca'] += 1

        plano.append({
            'codigo': codigo, 'nome': nome,
            'preco': max(precos) if precos else 0,
            'minimo': max(minimos) if minimos else 0,
            'quantidade': sum(l['quantidade'] or 0 for l in linhas),
            'ean': ean, 'codigo_peca': cp,
            'fica': linhas[0]['id'],
            'somem': [l['id'] for l in linhas[1:]],
            'slug': (classificar(nome) if nome else None) or SEM_CATEGORIA,
        })

    for p in plano:
        chave = NOME_POR_SLUG.get(p['slug'], 'Sem categoria')
        rel['por_categoria'][chave] = rel['por_categoria'].get(chave, 0) + 1
    rel['sem_categoria'] = sum(1 for p in plano if p['slug'] == SEM_CATEGORIA)
    rel['itens_movidos'] = len(plano)

    if ensaio:
        rel['categorias_criadas'] = len({p['slug'] for p in plano})
        rel['unidades_depois'] = sum(p['quantidade'] for p in plano)
        return rel

    # --- categorias do site, criadas so as que serao usadas
    id_por_slug = {}
    for slug in sorted({p['slug'] for p in plano}):
        nome_cat = NOME_POR_SLUG.get(slug, 'Sem categoria')
        row = (con.execute('SELECT id FROM categorias_bip WHERE slug=?', (slug,)).fetchone()
               or con.execute('SELECT id FROM categorias_bip WHERE nome=?', (nome_cat,)).fetchone())
        if row:
            id_por_slug[slug] = row[0]
            con.execute('UPDATE categorias_bip SET nome=?, slug=? WHERE id=?',
                        (nome_cat, slug, row[0]))
        else:
            cur = con.execute(
                'INSERT INTO categorias_bip (nome, slug, criado_em) VALUES (?,?,?)',
                (nome_cat, slug, agora()))
            id_por_slug[slug] = cur.lastrowid
            rel['categorias_criadas'] += 1

    # --- aplica: uma linha por codigo, na categoria certa
    for p in plano:
        con.execute(
            'UPDATE itens_bip SET categoria_id=?, nome=?, preco=?, quantidade=?, '
            '       minimo=?, ean=?, codigo_peca=?, atualizado_em=? WHERE id=?',
            (id_por_slug[p['slug']], p['nome'], p['preco'], p['quantidade'],
             p['minimo'], p['ean'], p['codigo_peca'], agora(), p['fica']))
        for morto in p['somem']:
            # o historico segue a peca que ficou, senao perderia a rastreabilidade
            con.execute('UPDATE movimentos SET item_id=? WHERE item_id=?', (p['fica'], morto))
            con.execute('DELETE FROM itens_bip WHERE id=?', (morto,))

    # --- limpa categorias que esvaziaram
    for v in [dict(r) for r in con.execute(
            'SELECT c.id, c.nome FROM categorias_bip c WHERE NOT EXISTS '
            '(SELECT 1 FROM itens_bip i WHERE i.categoria_id=c.id)')]:
        con.execute('DELETE FROM categorias_bip WHERE id=?', (v['id'],))
        rel['categorias_removidas'].append(v['nome'])

    rel['unidades_depois'] = con.execute(
        'SELECT COALESCE(SUM(quantidade),0) FROM itens_bip').fetchone()[0]
    return rel
