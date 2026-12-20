# -*- coding: utf-8 -*-
"""
Busca de peca por veiculo: marca, modelo, ano e (se quiser) motor.

DE ONDE VEM O TEXTO
  A coluna `aplicacoes_texto` guarda o que a planilha corrigida traz, do jeito
  que uma pessoa escreve:

      Volkswagen Gol, Voyage, Saveiro G5 a G8 (2008-2023); Audi A1 (2010-2018)
      Ford: Belina / Corcel / Scala (1968-1989), EcoSport 1.0, 1.6 (2003-2026)

  e `aplicacoes` guarda a lista estruturada que ja sobe para a loja. Este
  modulo le as DUAS e transforma cada uma numa lista de "clausulas":
  uma marca, os nomes de modelo, um ou mais intervalos de ano e os motores.

AS REGRAS QUE O RAUL PEDIU
  - Marca, modelo e ano sao obrigatorios: peca que nao diz um dos tres para
    aquele carro nao aparece.
  - Motor e opcional. Sem motor digitado, nada e cortado. Com motor digitado,
    so e cortada a peca que DIZ outra cilindrada (1.0 contra 1.6); a que nao
    fala de motor continua na lista, atras das que confirmam.

O QUE ESTE LEITOR NAO FINGE SABER
  Texto livre nao e dado estruturado. Quando a frase nao deixa claro de que
  carro ela fala, a clausula e descartada em vez de chutada: peca faltando na
  busca se acha na proxima tentativa; peca errada vai para o carro do cliente.
"""

import json
import re
import unicodedata
from functools import lru_cache

ANO_MIN, ANO_MAX = 1950, 2035
ABERTO = 9999                 # "em diante": vale ate hoje e alem


# ---------------------------------------------------------------- texto
def normalizar(s):
    """Minusculo, sem acento, so letras e numeros separados por espaco."""
    s = unicodedata.normalize('NFKD', str(s or ''))
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


# Marca como aparece no texto (normalizada) -> nome de exibicao. Os apelidos
# vem do que a planilha realmente usa; marca fora desta lista nao vira busca.
_MARCAS = {
    'Fiat': ['fiat'],
    'Chevrolet': ['chevrolet', 'gm', 'general motors', 'chevy'],
    'Volkswagen': ['volkswagen', 'vw'],
    'Ford': ['ford'],
    'Renault': ['renault'],
    'Honda': ['honda'],
    'Hyundai': ['hyundai'],
    'Toyota': ['toyota'],
    'Nissan': ['nissan'],
    'Peugeot': ['peugeot'],
    'Citroën': ['citroen'],
    'Audi': ['audi'],
    'Kia': ['kia'],
    'Mitsubishi': ['mitsubishi'],
    'Jeep': ['jeep'],
    'Suzuki': ['suzuki'],
    'JAC': ['jac', 'jac motors'],
    'Mercedes-Benz': ['mercedes benz', 'mercedes'],
    'Seat': ['seat'],
    'Chery': ['chery', 'caoa chery'],
    'Alfa Romeo': ['alfa romeo', 'alfa'],
    'Subaru': ['subaru'],
    'Chrysler': ['chrysler'],
    'Troller': ['troller'],
    'Volvo': ['volvo'],
    'BMW': ['bmw'],
    'Dodge': ['dodge'],
    'Mazda': ['mazda'],
    'Land Rover': ['land rover'],
    'Lifan': ['lifan'],
    'Daewoo': ['daewoo'],
    'Lexus': ['lexus'],
    'Jaguar': ['jaguar'],
    'Gurgel': ['gurgel'],
    'Mini': ['mini'],
    'Lada': ['lada'],
    'Asia Motors': ['asia motors', 'asia'],
    'Daihatsu': ['daihatsu'],
    'Porsche': ['porsche'],
    'Ram': ['ram'],
    'Iveco': ['iveco'],
    'Smart': ['smart'],
    'Effa': ['effa'],
    'Saab': ['saab'],
    'Opel': ['opel'],
    'BYD': ['byd'],
    'GWM': ['gwm'],
    'Ssangyong': ['ssangyong'],
    'Maserati': ['maserati'],
    'Mahindra': ['mahindra'],
    'Agrale': ['agrale'],
    'Willys': ['willys'],
    'Hafei': ['hafei'],
    'Geely': ['geely'],
}
_APELIDO = {}
for _nome, _apelidos in _MARCAS.items():
    for _a in _apelidos:
        _APELIDO[_a] = _nome
# Casa a MAIOR marca primeiro: "alfa romeo" antes de "alfa", "land rover"
# antes de qualquer palavra solta.
_APELIDOS_ORDEM = sorted(_APELIDO, key=lambda a: -len(a))


def marca_de(texto):
    """A marca no INICIO do texto, ou None. Devolve (nome, resto_original)."""
    norm = normalizar(texto)
    for ap in _APELIDOS_ORDEM:
        if norm == ap or norm.startswith(ap + ' '):
            # corta do original o mesmo numero de palavras que o apelido tem
            n = len(ap.split())
            palavras = re.split(r'(\s+|/)', texto.strip())
            visto, i = 0, 0
            while i < len(palavras) and visto < n:
                if palavras[i].strip() and palavras[i] != '/':
                    visto += 1
                i += 1
            resto = ''.join(palavras[i:]).lstrip(' :/-–')
            return _APELIDO[ap], resto
    return None, texto


def marca_digitada(texto):
    """O que a pessoa digitou no campo Marca, virado no nome canonico."""
    norm = normalizar(texto)
    return _APELIDO.get(norm) or next(
        (n for n in _MARCAS if normalizar(n) == norm), None)


# ---------------------------------------------------------------- anos
_ABRE = r'(?:\+|em diante|ou mais|adiante|pra frente|para frente|ate hoje|atual(?:mente)?|presente)'
_RE_ANO = re.compile(
    r'(?<!\d)((?:19|20)\d{2})(?!\d)'
    r'(?:\s*(?P<sep>-|–|—|/|\ba\b|\bate\b)\s*(?P<b>(?:19|20)\d{2}(?!\d)|\?|' + _ABRE + r')?)?'
    r'\s*(?P<abre>' + _ABRE + r')?')
_RE_A_PARTIR = re.compile(r'a partir d[eo]\s*((?:19|20)\d{2})')
_RE_ATE = re.compile(r'(?<![\d/-])ate\s*((?:19|20)\d{2})')


def anos(texto):
    """Os intervalos de ano que a frase cita: [(2008, 2023), (2018, 9999)]."""
    bruto = str(texto or '').lower()
    t = unicodedata.normalize('NFKD', bruto)
    t = ''.join(c for c in t if not unicodedata.combining(c))
    saida = []

    for m in _RE_A_PARTIR.finditer(t):
        saida.append((int(m.group(1)), ABERTO))
    t = _RE_A_PARTIR.sub(' ', t)

    for m in _RE_ATE.finditer(t):
        saida.append((ANO_MIN, int(m.group(1))))
    t = _RE_ATE.sub(' ', t)

    for m in _RE_ANO.finditer(t):
        a = int(m.group(1))
        sep, b, abre = m.group('sep'), m.group('b'), m.group('abre')
        if b and b.isdigit():
            b = int(b)
            if sep == '/':
                a, b = min(a, b), max(a, b)
            fim = ABERTO if abre else b
            if fim != ABERTO and fim < a:
                continue
            saida.append((a, fim))
        elif b or abre or (sep and not b and re.search(r'\?', bruto[m.start():m.end() + 2])):
            saida.append((a, ABERTO))
        else:
            saida.append((a, a))
    return [(a, b) for a, b in saida if ANO_MIN <= a <= ANO_MAX]


def ano_cabe(intervalos, ano):
    return any(a <= ano <= b for a, b in intervalos)


# ---------------------------------------------------------------- motor
_RE_CILINDRADA = re.compile(r'(?<![\d.,])([0-8])[.,]([0-9])(?![\d])')
_PALAVRAS_MOTOR = {
    'turbo', 'tsi', 'tfsi', 'tdi', 'ecoboost', 'vtec', 'flex', 'gnv', 'diesel',
    'gasolina', 'etanol', 'alcool', 'mpi', 'sohc', 'dohc', 'v6', 'v8', 'twinport',
    'firefly', 'fire', 'etorq', 'e torq', 'gse', 'multiair', 'hdi', 'thp',
}
_RE_VALVULAS = re.compile(r'\b(\d{1,2})v\b')


def cilindradas(texto):
    t = re.sub(r'\bate\b.*', '', str(texto or ''))
    achadas = set()
    for m in _RE_CILINDRADA.finditer(str(texto or '')):
        valor = '%s.%s' % (m.group(1), m.group(2))
        if 0.6 <= float(valor) <= 8.0:
            achadas.add(valor)
    return achadas


def palavras_motor(texto):
    norm = normalizar(texto)
    achadas = {p for p in norm.split() if p in _PALAVRAS_MOTOR}
    achadas |= {'%sv' % n for n in _RE_VALVULAS.findall(norm)}
    return achadas


# ---------------------------------------------------------------- clausulas
_NOTA = re.compile(
    r'^(equival|c[oó]digo|oem\b|ean\b|medida|dimens|tamb[eé]m|conferir|confirmar|'
    r'confira|par\b|s[oó]\b|uso\b|qualquer|outros?|ve[ií]culos|universal|motores?\s+d[aeo]|'
    r'vers[oõ]es|geralmente|lado\b|aplica[cç][aã]o|n[aã]o\b|vendid|usad|compat|substitui|'
    r'obs|nota|tipo\b|encaixe|rosca|serve|indicad|ideal|para\b|conforme|sem\b|com\b|'
    r'cl[aá]ssicos?|geradores|luzes)', re.I)
_PREFIXO_POSICAO = re.compile(
    r'^(dianteir[ao]s?|traseir[ao]s?|passageiro|motorista|esquerd[ao]|direit[ao]|'
    r'lado[^:]*|vigia|eixo[^:]*)[^:]{0,30}:\s*', re.I)


def _cortar_fora_de_parenteses(texto, separadores=','):
    """Divide em virgulas/barras que NAO estao dentro de parenteses."""
    partes, atual, fundo = [], [], 0
    for c in texto:
        if c in '([':
            fundo += 1
        elif c in ')]':
            fundo = max(0, fundo - 1)
        if fundo == 0 and c in separadores:
            partes.append(''.join(atual))
            atual = []
        else:
            atual.append(c)
    partes.append(''.join(atual))
    return [p.strip() for p in partes if p.strip()]


def _sem_parenteses(texto):
    return re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', texto)


def _limpar_sufixos(texto):
    """Tira o que o documento acrescenta depois do carro: litros e observacao."""
    texto = re.split(r'\s·\s', texto)[0]
    texto = re.split(r'\s—\s', texto)[0]
    return texto.strip()


def clausulas_de_texto(texto):
    """Texto livre -> [{marca, nome, intervalos, cilindradas, motor}]."""
    saida = []
    if not texto:
        return saida

    for segmento in re.split(r';|\n', str(texto)):
        segmento = _limpar_sufixos(segmento)
        if not segmento:
            continue
        segmento = _PREFIXO_POSICAO.sub('', segmento)
        marca_fixa, resto = marca_de(re.sub(r'^([^:()]{2,24}):\s*', r'\1 ', segmento))
        if not marca_fixa and _NOTA.match(segmento):
            continue

        # "Gol 1.0 (1995-2005) e 1.6/1.8 (1995-2013)": cada cilindrada tem o
        # seu periodo, e juntar os dois num item faria o 1.0 valer ate 2013.
        segmento = re.sub(r'(\([^)]*(?:19|20)\d{2}[^)]*\))\s+e\s+(?=\d[.,]\d)',
                          lambda m: m.group(1) + ', ', segmento)
        itens = _cortar_fora_de_parenteses(segmento)
        marca = None
        pendentes = []            # clausulas sem ano esperando o proximo com ano
        ultima_nome = ''
        for item in itens:
            if _NOTA.match(item) and not marca_de(item)[0]:
                # nota no meio da lista: nada depois dela e do carro
                if re.match(r'^(equival|c[oó]digo|oem|ean|medida|dimens|tamb|conferir|confirmar)',
                            item, re.I):
                    break
                continue

            m, corpo = marca_de(re.sub(r'^([^:()]{2,24}):\s*', r'\1 ', item))
            if m:
                marca, item = m, corpo
                ultima_nome = ''
                pendentes = _fechar(pendentes, saida, [])
            if not marca or not item:
                continue

            ini = item.lstrip()
            fragmento_motor = bool(re.match(r'^\d[.,]\d', ini))
            minusculo = ini[:1].islower()

            if minusculo and saida_ou_pend(pendentes, saida):
                # "alcool", "gasolina e etanol": continua o item anterior
                _anexar(pendentes, saida, item)
                continue

            nome_item = item if not fragmento_motor else (ultima_nome + ' ' + item)
            ints = anos(item)
            cl = {
                'marca': marca,
                'nome': nome_item,
                'intervalos': ints,
                'cilindradas': cilindradas(item),
                'motor': palavras_motor(item),
            }
            if not fragmento_motor:
                ultima_nome = _sem_parenteses(item)
                # o "modelo" que os motores seguintes herdam: so ate a cilindrada
                ultima_nome = re.split(r'\s\d[.,]\d', ultima_nome)[0]
            if ints:
                pendentes = _fechar(pendentes, saida, ints)
                saida.append(cl)
            else:
                pendentes.append(cl)
        _fechar(pendentes, saida, [])
    return saida


def saida_ou_pend(pendentes, saida):
    return bool(pendentes or saida)


def _anexar(pendentes, saida, texto):
    alvo = pendentes[-1] if pendentes else saida[-1]
    alvo['cilindradas'] |= cilindradas(texto)
    alvo['motor'] |= palavras_motor(texto)
    if not alvo['intervalos']:
        alvo['intervalos'] = anos(texto)


def _fechar(pendentes, saida, intervalos):
    """Clausulas sem ano herdam o ano do proximo item da lista; sem proximo
    com ano, ficam sem ano (entram so na lista "cita, mas nao diz o ano")."""
    for cl in pendentes:
        cl['intervalos'] = list(intervalos)
        saida.append(cl)
    return []


def clausulas_de_json(texto):
    """A lista estruturada que sobe para a loja (brand/model/version/anos)."""
    try:
        lista = json.loads(texto) if texto else []
    except (TypeError, ValueError):
        return []
    saida = []
    for a in lista if isinstance(lista, list) else []:
        if not isinstance(a, dict):
            continue
        marca = marca_digitada(a.get('brand') or '') or (str(a.get('brand') or '').strip() or None)
        modelo = str(a.get('model') or '').strip()
        if not (marca and modelo):
            continue
        versao = str(a.get('version') or '').strip()
        try:
            ini = int(str(a.get('year_start') or '').strip()[:4])
        except ValueError:
            ini = None
        try:
            fim = int(str(a.get('year_end') or '').strip()[:4])
        except ValueError:
            fim = None
        ints = []
        if ini and ANO_MIN <= ini <= ANO_MAX:
            ints = [(ini, fim if fim and fim >= ini else ABERTO)]
        saida.append({
            'marca': marca, 'nome': (modelo + ' ' + versao).strip(),
            'modelo': modelo, 'intervalos': ints,
            'cilindradas': cilindradas(versao), 'motor': palavras_motor(versao),
        })
    return saida


@lru_cache(maxsize=4096)
def _clausulas_cache(texto, json_texto):
    todas = clausulas_de_json(json_texto) + clausulas_de_texto(texto)
    for cl in todas:
        cl['tokens'] = frozenset(normalizar(_sem_parenteses(cl['nome'])).split())
    return tuple(todas)


def clausulas(texto, json_texto):
    return _clausulas_cache(texto or '', json_texto or '')


# ---------------------------------------------------------------- modelos
_PARA_NOME = _PALAVRAS_MOTOR | {'ap', 'ea111', 'ea211', 'ea888', 'fsi', 'cfi', 'mi',
                                'motor', 'motores', 'conforme', 'versao', 'versoes',
                                'ate', 'com', 'sem', 'de', 'do', 'da', 'para', 'ou', 'e'}
# Palavras que descrevem a versao, nao o modelo: "Gol G5", "Golf Mk7", "Onix Hatch".
_VERSAO = {'hatch', 'sedan', 'sw', 'wagon', 'variant', 'plus', 'special', 'highline',
           'comfortline', 'trendline', 'high', 'black', 'dupla', 'at', 'mt', 'mk',
           'geracao', 'novo', 'nova', 'antigo', 'antiga', 'cabine', 'cs', 'cd', 'ce'}
_RE_VERSAO = re.compile(r'^(?:g\d(?:\.\d)?|mk\d|[ivx]{1,4}|\d[.,]\d|\d{1,2}v|\d{2,4}cv|\d+a)$', re.I)


def nomes_de_modelo(cl):
    """O nome-base do modelo de uma clausula, para sugerir enquanto digita.

    So sugere: a busca em si casa por palavras soltas, nao por esta lista. Por
    isso ela pode ser rigorosa e deixar de fora o que parece lixo ("G5", "High").
    """
    if not cl['intervalos']:
        return []
    corpo = _sem_parenteses(cl['nome'])
    achados = []
    for posicao, pedaco in enumerate(re.split(r'\s*/\s*', corpo)):
        palavras = []
        for p in pedaco.split():
            n = (normalizar(p).split() or [''])[0]
            if not n or _RE_VERSAO.match(p) or n in _PARA_NOME or n in _VERSAO:
                break
            if p[:1].islower() and palavras:
                break
            palavras.append(p)
            if len(palavras) == 2:
                break
        nome = ' '.join(palavras).strip(' -:+.,')
        if len(nome) < 2 or len(nome) > 24 or not nome[:1].isalnum() or nome[:1].islower():
            continue
        if marca_de(nome)[0] or re.search(r'["*ª]|\d{4}', nome) or _RE_VERSAO.match(nome):
            continue
        if posicao and nome.isupper():
            continue                  # "ED / EDX / ELX": versao, nao modelo
        achados.append(nome)
    return achados


# ---------------------------------------------------------------- busca
def _motor_consulta(motor):
    norm = str(motor or '').lower().replace(',', '.')
    cil = {'%s.%s' % (m.group(1), m.group(2)) for m in _RE_CILINDRADA.finditer(norm)}
    resto = palavras_motor(norm)
    return cil, resto


def buscar(pecas, marca, modelo, ano, motor=''):
    """Casa a consulta com a lista de pecas.

    `pecas` e uma lista de dicionarios com `aplicacoes_texto` e `aplicacoes`
    (as duas colunas do banco). Devolve (certas, sem_ano):
      certas   marca, modelo E ano batem; motor so corta se disser outra coisa
      sem_ano  a peca cita marca e modelo mas nao diz o ano -- vai numa lista a
               parte, para o vendedor saber que existe e conferir no catalogo
    """
    marca_n = marca_digitada(marca) or str(marca or '').strip()
    tokens = frozenset(normalizar(modelo).split())
    cil_q, extras_q = _motor_consulta(motor)
    certas, sem_ano = [], []
    if not marca_n or not tokens:
        return certas, sem_ano

    for p in pecas:
        melhor = None
        sem = None
        for cl in clausulas(p.get('aplicacoes_texto'), p.get('aplicacoes')):
            if cl['marca'] != marca_n or not tokens <= cl['tokens']:
                continue
            if not cl['intervalos']:
                sem = sem or cl
                continue
            if not ano_cabe(cl['intervalos'], ano):
                continue
            # motor: so a CILINDRADA corta, e so quando a clausula diz uma
            if cil_q and cl['cilindradas'] and not (cil_q & cl['cilindradas']):
                continue
            pontos = 0
            if cil_q and cl['cilindradas']:
                pontos += 4
            elif cil_q:
                pontos -= 1
            if extras_q and (extras_q & cl['motor']):
                pontos += len(extras_q & cl['motor'])
            # modelo logo depois da marca vale mais que modelo no meio da lista
            primeiro = normalizar(_sem_parenteses(cl['nome'])).split()
            if primeiro[:len(tokens)] and frozenset(primeiro[:len(tokens)]) == tokens:
                pontos += 2
            if melhor is None or pontos > melhor[0]:
                melhor = (pontos, cl)
        if melhor:
            certas.append((melhor[0], melhor[1], p))
        elif sem and not any(c[2] is p for c in certas):
            sem_ano.append((0, sem, p))

    certas.sort(key=lambda t: (-t[0], -(int(t[2].get('quantidade') or 0) > 0),
                               normalizar(t[2].get('nome'))))
    sem_ano.sort(key=lambda t: normalizar(t[2].get('nome')))
    return certas, sem_ano


def opcoes(pecas):
    """Marcas e modelos conhecidos, para o campo sugerir enquanto se digita."""
    por_marca = {}
    for p in pecas:
        for cl in clausulas(p.get('aplicacoes_texto'), p.get('aplicacoes')):
            alvo = por_marca.setdefault(cl['marca'], {})
            for nome in nomes_de_modelo(cl):
                alvo.setdefault(normalizar(nome), nome)
    return {m: sorted(v.values(), key=normalizar) for m, v in sorted(
        por_marca.items(), key=lambda kv: normalizar(kv[0]))}


def descrever(cl):
    """A clausula de volta em frase curta, para mostrar "serve no ...".

    O texto original ja traz o ano quando a pessoa o escreveu; so quando o ano
    veio emprestado do item seguinte (ou da lista estruturada) e que ele entra
    aqui, para a frase nunca aparecer sem periodo.
    """
    texto = ' '.join(cl['nome'].split())
    ints = cl['intervalos']
    if ints and not re.search(r'(?:19|20)\d{2}', texto):
        pedacos = []
        for a, b in ints:
            pedacos.append('%d em diante' % a if b == ABERTO else (str(a) if a == b else '%d-%d' % (a, b)))
        texto += ' (%s)' % ', '.join(pedacos)
    return ('%s %s' % (cl['marca'], texto)).strip()
