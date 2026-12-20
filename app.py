"""
Estoque DS - aplicativo desktop de organizacao de estoque
Backend: Python + SQLite + pywebview

Reconstruido a partir do EstoqueDS.exe (v1.1) com as seguintes mudancas:
  - bip_deploy agora SOMA a quantidade quando o codigo ja existe na categoria
    (antes criava uma linha nova duplicada)
  - consulta instantanea por codigo (popup "consultor" da bipagem global)
  - edicao / exclusao de itens e categorias
  - historico de movimentacoes (entrada / saida / ajuste)
  - alerta de estoque baixo
  - consolidacao de duplicados antigos + backup do banco
  - exportacao CSV
"""

import os
import sys
import csv
import json
import shutil
import base64
import sqlite3
import secrets
import datetime

import sync
import baixas
import despesas
import documento
import catalogo
import compras
import atualizador
import veiculos

# Versao deste executavel. E ela que o atualizador compara com a publicada --
# entao TEM que subir a cada release, senao as maquinas nunca se atualizam.
VERSAO = '3.17.1'


from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet, InvalidToken


# ---------------------------------------------------------------- caminhos
def dir_exe():
    """Pasta onde o app esta (funciona rodando como script ou como .exe)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def dir_ui():
    """Pasta dos arquivos de interface (dentro do bundle quando e .exe)."""
    if getattr(sys, 'frozen', False):
        return os.path.join(sys._MEIPASS, 'ui')
    return os.path.join(dir_exe(), 'ui')


def dir_dados():
    """Pasta dos arquivos de dados que vao dentro do app (a planilha corrigida)."""
    if getattr(sys, 'frozen', False):
        return os.path.join(sys._MEIPASS, 'dados')
    return os.path.join(dir_exe(), 'dados')


DB_PATH = os.environ.get('ESTOQUE_DB', os.path.join(dir_exe(), 'estoque.db'))


# ---------------------------------------------------------------- banco
def conectar():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    return con


def agora():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M')


def init_db():
    con = conectar()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS config (
            chave TEXT PRIMARY KEY,
            valor TEXT
        );

        CREATE TABLE IF NOT EXISTS chaves (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            nome        TEXT NOT NULL,
            valor_cript TEXT NOT NULL,
            criado_em   TEXT
        );

        CREATE TABLE IF NOT EXISTS categorias_bip (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            nome      TEXT NOT NULL UNIQUE,
            criado_em TEXT
        );

        CREATE TABLE IF NOT EXISTS itens_bip (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            categoria_id INTEGER NOT NULL REFERENCES categorias_bip(id) ON DELETE CASCADE,
            ordem        INTEGER NOT NULL,
            codigo       TEXT NOT NULL,
            nome         TEXT DEFAULT '',
            preco        REAL DEFAULT 0,
            quantidade   INTEGER DEFAULT 1,
            criado_em    TEXT
        );

        CREATE TABLE IF NOT EXISTS movimentos (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id   INTEGER,
            codigo    TEXT,
            nome      TEXT,
            delta     INTEGER NOT NULL,
            saldo     INTEGER,
            motivo    TEXT,
            criado_em TEXT
        );

        CREATE INDEX IF NOT EXISTS ix_itens_codigo ON itens_bip (codigo);
        CREATE INDEX IF NOT EXISTS ix_mov_data     ON movimentos (id DESC);
    """)

    # coluna nova em bancos antigos
    colunas = {r['name'] for r in con.execute('PRAGMA table_info(itens_bip)')}
    if 'minimo' not in colunas:
        con.execute('ALTER TABLE itens_bip ADD COLUMN minimo INTEGER DEFAULT 0')
    if 'atualizado_em' not in colunas:
        con.execute('ALTER TABLE itens_bip ADD COLUMN atualizado_em TEXT')

    sync.init_sync(con)
    compras.init_compras(con)
    baixas.init_baixas(con)
    despesas.init_despesas(con)

    con.commit()
    con.close()
    tentar_indice_unico()
    backup_automatico()
    migrar_catalogo_uma_vez()
    migrar_custo_uma_vez()
    migrar_planilha_uma_vez()
    limpar_testes_uma_vez()


def backup_automatico(maximo=30):
    """Copia o banco ao abrir o app, no maximo uma vez por dia.

    O estoque.db E o negocio -- o resto do app se regera compilando de novo.
    Backup que depende de alguem lembrar de clicar nao e backup. Guarda os
    ultimos 30 dias e vai apagando os mais velhos, para nao encher o disco.
    """
    try:
        hoje = datetime.datetime.now().strftime('%Y%m%d')
        if cfg_get('backup_dia') == hoje:
            return None

        pasta = os.path.join(dir_exe(), 'backups')
        os.makedirs(pasta, exist_ok=True)
        destino = os.path.join(pasta, 'auto-%s.db' % hoje)
        if not os.path.exists(destino):
            shutil.copy2(DB_PATH, destino)

        antigos = sorted(f for f in os.listdir(pasta) if f.startswith('auto-'))
        for f in antigos[:-maximo]:
            try:
                os.remove(os.path.join(pasta, f))
            except OSError:
                pass

        cfg_set('backup_dia', hoje)
        return destino
    except Exception:
        # Backup que falha nunca pode impedir o app de abrir.
        return None


def migrar_catalogo_uma_vez():
    """Separa EAN de codigo de peca e adota as categorias do site.

    Roda UMA vez, e faz backup antes: ela reescreve todas as linhas de
    itens_bip e funde as duplicatas. Se algo der errado, o banco anterior
    esta inteiro em backups/.
    """
    if cfg_get('catalogo_v3'):
        return None

    try:
        os.makedirs(os.path.join(dir_exe(), 'backups'), exist_ok=True)
        destino = os.path.join(
            dir_exe(), 'backups',
            'antes-do-catalogo-%s.db' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
        shutil.copy2(DB_PATH, destino)
    except Exception:
        return None            # sem backup nao migra: nao vale o risco

    con = conectar()
    try:
        rel = catalogo.migrar(con, agora, ensaio=False)
        con.commit()
        cfg_set('catalogo_v3', '1')
        return rel
    except Exception:
        con.rollback()
        return None
    finally:
        con.close()


def limpar_testes_uma_vez():
    """Tira do banco as pecas e vendas de teste que vazaram pela sincronizacao.

    POR QUE ISTO EXISTE
      Os canais de catalogo e de baixas foram testados com duas maquinas de
      mentira falando com o servidor DE PRODUCAO. As maquinas de verdade
      fizeram o que deviam: puxaram aquele catalogo e aquelas vendas. O
      resultado foram 14 pecas ZZTESTE (116 unidades que nao existem) e umas
      vendas somando no faturamento.

      Parte disso o servidor ja desfaz sozinho -- as pecas viraram lapide e as
      vendas foram estornadas. Mas as baixas cujas linhas eu ja tinha apagado
      do servidor nao tem como receber o cancelamento: sem a linha la, nao ha
      o que mandar. Essas so saem por aqui.

      Roda uma vez por banco (flag limpeza_testes_v1) e nao tem efeito em
      maquina que nunca recebeu nada disso.
    """
    con = conectar()
    try:
        # Tudo na MESMA conexao, inclusive a flag: abrir outra para ler o
        # config no meio de uma transacao de escrita trava o banco contra si
        # mesmo ("database is locked") e a faxina nunca rodava.
        feito = con.execute("SELECT valor FROM config WHERE chave='limpeza_testes_v1'").fetchone()
        if feito:
            return
        baixas.init_baixas(con)
        sync.init_sync(con)

        padroes = ('pc-cx-%', 'pc-teste-%', 'pc-exc-%', 'pc-atr-%')
        onde_disp = ' OR '.join(['dispositivo LIKE ?'] * len(padroes))

        apagadas = con.execute(
            'SELECT id FROM baixas WHERE ' + onde_disp, padroes).fetchall()
        for r in apagadas:
            con.execute('DELETE FROM baixas_itens WHERE baixa_id=?', (r['id'],))
            con.execute('DELETE FROM baixas WHERE id=?', (r['id'],))

        # As pecas tambem, para a maquina que por algum motivo nao receber a
        # lapide. Apagar aqui nao conta para ninguem (nao enche a caixa de
        # saida) -- e so faxina local, e o servidor ja tem a lapide.
        pecas = con.execute(
            "SELECT id, codigo FROM itens_bip WHERE codigo LIKE 'ZZTESTE%'").fetchall()
        for r in pecas:
            con.execute('DELETE FROM movimentos WHERE item_id=?', (r['id'],))
            con.execute('DELETE FROM itens_bip WHERE id=?', (r['id'],))
            con.execute('DELETE FROM sync_exclusoes WHERE codigo=?', (r['codigo'],))

        # E as gavetas que ficaram vazias por causa delas.
        con.execute(
            "DELETE FROM categorias_bip "
            " WHERE nome IN ('Recadastradas', 'Testes de caixa', "
            "                'Testes de sincronizacao', 'Testes de atraso', "
            "                'Testes de atraso 2', 'Testes de exclusao', "
            "                'Recebidas de outro computador') "
            "   AND id NOT IN (SELECT DISTINCT categoria_id FROM itens_bip)")

        con.execute("INSERT INTO config (chave, valor) VALUES ('limpeza_testes_v1','1') "
                    "ON CONFLICT(chave) DO UPDATE SET valor='1'")
        con.commit()
        if apagadas or pecas:
            print('faxina: %d venda(s) e %d peca(s) de teste removidas'
                  % (len(apagadas), len(pecas)))
    except Exception as e:
        print('faxina dos testes falhou (segue o jogo):', e)
    finally:
        con.close()


def migrar_custo_uma_vez():
    """Da valor de compra as pecas antigas (preco de venda = compra + 30%).

    Uma vez so, com backup antes: nas pecas que ja tem compra registrada ela
    TROCA o preco de venda. Nas demais o preco fica parado e o custo e o
    teorico -- ver compras.migrar_custo.
    """
    if cfg_get('custo_v1'):
        return None

    try:
        os.makedirs(os.path.join(dir_exe(), 'backups'), exist_ok=True)
        destino = os.path.join(
            dir_exe(), 'backups',
            'antes-do-custo-%s.db' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
        shutil.copy2(DB_PATH, destino)
    except Exception:
        return None            # sem backup nao migra: nao vale o risco

    con = conectar()
    try:
        rel = compras.migrar_custo(con)
        con.commit()
        cfg_set('custo_v1', '1')
        return rel
    except Exception:
        con.rollback()
        return None
    finally:
        con.close()


PLANILHA_ARQUIVO = 'planilha-2026-10-12.json'
PLANILHA_FLAG = 'planilha_20261012'


def migrar_planilha_uma_vez():
    """Aplica a planilha corrigida: nome, descricao curta e aplicacoes.

    O arquivo vem DENTRO do app (pasta dados), e por isso as tres maquinas
    chegam ao mesmo lugar sozinhas, cada uma na hora que atualizar -- nada de
    levar a planilha de computador em computador.

    O que muda e o que fica:
      nome         troca pelo da planilha quando ela traz um e ele e diferente;
                   so aqui o carimbo da peca sobe, porque o nome VIAJA pelo
                   catalogo e as outras maquinas precisam aceita-lo
      descricao    texto novo, local
      aplicacoes   vao para `aplicacoes_texto` (a busca por veiculo). A lista
                   estruturada `aplicacoes`, que sobe para a loja, NAO e
                   tocada: a loja e publica, e texto livre nao entra nela sem
                   alguem pedir
      quantidade, custo, preco, categoria, foto: nada disso e mexido

    Uma vez so, com backup antes. Sem o arquivo ou sem backup, nao faz nada.
    """
    if cfg_get(PLANILHA_FLAG):
        return None
    caminho = os.path.join(dir_dados(), PLANILHA_ARQUIVO)
    if not os.path.exists(caminho):
        return None
    try:
        with open(caminho, encoding='utf-8') as fh:
            linhas = json.load(fh)
    except (OSError, ValueError):
        return None

    try:
        os.makedirs(os.path.join(dir_exe(), 'backups'), exist_ok=True)
        destino = os.path.join(
            dir_exe(), 'backups',
            'antes-da-planilha-%s.db' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
        shutil.copy2(DB_PATH, destino)
    except Exception:
        return None            # sem backup nao migra: nao vale o risco

    con = conectar()
    try:
        rel = {'linhas': len(linhas), 'nomes': 0, 'descricoes': 0,
               'aplicacoes': 0, 'sem_peca': 0}
        for L in linhas:
            codigo = str(L.get('codigo') or '').strip()
            itens = con.execute('SELECT id, nome FROM itens_bip WHERE codigo = ?',
                                (codigo,)).fetchall()
            if not itens and codigo.strip('0'):
                # a planilha as vezes perde o zero da frente do codigo
                itens = con.execute(
                    "SELECT id, nome FROM itens_bip WHERE LTRIM(codigo, '0') = LTRIM(?, '0')",
                    (codigo,)).fetchall()
            if not itens:
                rel['sem_peca'] += 1
                continue

            nome = (L.get('nome') or '').strip()
            descricao = (L.get('descricao') or '').strip() or None
            apl = (L.get('aplicacoes') or '').strip() or None
            for it in itens:
                if descricao:
                    con.execute('UPDATE itens_bip SET descricao = ? WHERE id = ?',
                                (descricao, it['id']))
                    rel['descricoes'] += 1
                if apl:
                    con.execute('UPDATE itens_bip SET aplicacoes_texto = ? WHERE id = ?',
                                (apl, it['id']))
                    rel['aplicacoes'] += 1
                if nome and nome != (it['nome'] or ''):
                    con.execute('UPDATE itens_bip SET nome = ?, atualizado_em = ? WHERE id = ?',
                                (nome, agora(), it['id']))
                    rel['nomes'] += 1
        con.commit()
        cfg_set(PLANILHA_FLAG, json.dumps(rel))
        return rel
    except Exception:
        con.rollback()
        return None
    finally:
        con.close()


def tentar_indice_unico():
    """
    Garante no proprio banco que nao existam dois registros do mesmo codigo
    dentro da mesma categoria. So consegue criar depois que os duplicados
    antigos forem consolidados - por isso a falha e silenciosa.
    """
    con = conectar()
    try:
        con.execute('CREATE UNIQUE INDEX IF NOT EXISTS ux_item_cat_codigo '
                    'ON itens_bip (categoria_id, codigo)')
        con.commit()
        ok = True
    except sqlite3.IntegrityError:
        ok = False
    finally:
        con.close()
    return ok


def cfg_get(chave, padrao=None):
    con = conectar()
    row = con.execute('SELECT valor FROM config WHERE chave=?', (chave,)).fetchone()
    con.close()
    return row['valor'] if row else padrao


def cfg_set(chave, valor):
    con = conectar()
    con.execute('INSERT INTO config (chave, valor) VALUES (?, ?) '
                'ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor', (chave, str(valor)))
    con.commit()
    con.close()


# Frase que acompanha o codigo na busca do Google, escrita para o resumo com
# IA responder as duas coisas de uma vez. Para mudar o texto, e so editar aqui.
PERGUNTA_GOOGLE = ('preciso do nome completo da peca e do preco de venda '
                   'em media para colocar no meu catalogo do site')


def registrar_movimento(con, item_id, codigo, nome, delta, saldo, motivo, sincronizar=True,
                        tipo=None, valor_unitario=None, valor_total=None, baixa_id=None,
                        custo_unitario=None):
    """Funil unico do estoque: bip_deploy, item_ajustar, item_atualizar,
    item_excluir e a consolidacao passam todos por aqui.

    Por isso e aqui -- e so aqui -- que a fila de sincronizacao com o site e
    alimentada. Um gancho num lugar so cobre o app inteiro.

    sincronizar=False para movimento que VEIO do site: devolve-lo pra fila
    faria o app mandar de volta a baixa que o proprio site acabou de fazer.

    tipo diz se aquilo foi dinheiro ('venda') ou conserto de contagem
    ('ajuste'/'entrada'). Quem nao passa e classificado pelo texto do motivo,
    entao todo chamador antigo continua valendo sem mudar uma linha.

    custo_unitario congela o que a peca custava agora, para o lucro bruto do
    periodo nao ser recalculado com o custo de amanha.
    """
    quando = agora()
    if tipo is None:
        tipo = baixas.classificar(motivo, delta)
    cur = con.execute(
        'INSERT INTO movimentos (item_id, codigo, nome, delta, saldo, motivo, criado_em, '
        '                        tipo, valor_unitario, valor_total, baixa_id, custo_unitario) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (item_id, codigo, nome, delta, saldo, motivo, quando,
         tipo, valor_unitario, valor_total, baixa_id, custo_unitario))

    if sincronizar and delta and (codigo or '').strip():
        try:
            sync.enfileirar(con, cur.lastrowid, quando)
        except Exception:
            # Sincronizacao com problema nunca pode impedir o estoque de ser
            # gravado. O movimento ja esta no SQLite; no maximo nao sobe agora.
            pass


# ------------------------------------------------------------- baixa unica
def _gravar_baixa(con, tipo, motivo, itens, desconto=0.0, observacao='', origem='aba'):
    """Uma baixa inteira -- cabecalho, estoque e movimentos -- num lugar so.

    Todo caminho que tira peca do estoque de proposito passa por aqui: a aba
    Baixas, o FECHAR VENDA do modo vendedor e o "-1 vendi" do popup. Um lugar
    so decidindo o que e dinheiro e o que e conserto de contagem e o que
    impede os tres de discordarem entre si.

    A politica antiga continua valendo: vender mais do que o sistema tem NAO
    e bloqueado -- a prateleira manda. Mas o registro se divide em dois:
      - o movimento grava o que REALMENTE saiu da contagem;
      - o valor cobra o que foi REALMENTE vendido.
    Se o vendedor achou 3 e o sistema tinha 2, o estoque cai 2 e o cliente
    pagou 3. Forcar os dois numeros a serem o mesmo mentiria em um dos lados.
    """
    ehVenda = (tipo == 'venda')
    texto_motivo = baixas.rotulo_motivo(motivo)

    try:
        desconto = max(0.0, float(desconto or 0))
    except (TypeError, ValueError):
        desconto = 0.0
    if not ehVenda:
        desconto = 0.0            # ajuste nao tem preco, entao nao tem desconto

    linhas, avisos, subtotal, pecas = [], [], 0.0, 0
    custo_total = 0.0

    for bruto in (itens or []):
        item_id = int(bruto.get('id') or 0)
        qtd = max(1, int(bruto.get('quantidade') or 1))
        atual = con.execute('SELECT * FROM itens_bip WHERE id=?', (item_id,)).fetchone()
        if not atual:
            continue

        # Preco: o da tela quando o usuario mexeu nele, senao o do cadastro.
        preco = bruto.get('preco', None)
        try:
            preco = float(preco) if preco not in (None, '') else float(atual['preco'] or 0)
        except (TypeError, ValueError):
            preco = float(atual['preco'] or 0)
        if not ehVenda:
            preco = 0.0

        tinha = int(atual['quantidade'] or 0)
        saldo = max(0, tinha - qtd)
        saiu = tinha - saldo
        if qtd > tinha:
            avisos.append('%s: baixou %d, o sistema tinha %d'
                          % ((atual['nome'] or atual['codigo']), qtd, tinha))

        valor = preco * qtd if ehVenda else None
        subtotal += (valor or 0)
        pecas += qtd

        # Custo de agora, guardado na linha: e o que faz o lucro do periodo
        # continuar valendo depois da proxima recompra mudar o custo da peca.
        custo_un = float(atual['custo'] or 0) if ehVenda else None
        custo_total += (custo_un or 0) * qtd

        linhas.append({'item_id': item_id, 'codigo': atual['codigo'],
                       'nome': atual['nome'] or atual['codigo'],
                       'quantidade': qtd, 'saiu': saiu, 'restam': saldo,
                       'preco': preco if ehVenda else None,
                       'valor': valor, 'saldo': saldo,
                       'custo_unitario': custo_un,
                       'custo_estimado': bool(atual['custo_estimado']) if ehVenda else False})

    if not linhas:
        return None

    desconto = min(desconto, subtotal)          # nao existe venda negativa
    total = subtotal - desconto
    quando = agora()

    cur = con.execute(
        'INSERT INTO baixas (tipo, motivo, observacao, origem, pecas, subtotal, '
        '                    desconto, total, custo, cancelada, criado_em) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)',
        (tipo, motivo, (observacao or '').strip(), origem, pecas,
         subtotal if ehVenda else 0, desconto, total if ehVenda else 0,
         custo_total if ehVenda else 0, quando))
    baixa_id = cur.lastrowid

    detalhe = texto_motivo
    if desconto > 0:
        detalhe += ' (desconto de R$ %.2f)' % desconto

    for L in linhas:
        con.execute('UPDATE itens_bip SET quantidade=?, atualizado_em=? WHERE id=?',
                    (L['saldo'], quando, L['item_id']))
        # A peca da venda, guardada na venda. O movimento conta a historia do
        # ESTOQUE; isto conta a historia da VENDA, e e o que viaja para os
        # outros computadores -- onde movimento nenhum existe.
        con.execute(
            'INSERT INTO baixas_itens (baixa_id, codigo, nome, quantidade, preco, '
            '                          valor, custo_unitario) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (baixa_id, L['codigo'], L['nome'], L['quantidade'],
             L['preco'], L['valor'], L['custo_unitario']))
        registrar_movimento(con, L['item_id'], L['codigo'], L['nome'],
                            -L['saiu'], L['saldo'], detalhe,
                            tipo=tipo, valor_unitario=L['preco'],
                            valor_total=L['valor'], baixa_id=baixa_id,
                            custo_unitario=L['custo_unitario'])

    # Caixa de saida: esta baixa ainda nao foi contada aos outros computadores.
    sync.registrar_baixa(con, baixa_id, quando)

    return {'baixa_id': baixa_id, 'tipo': tipo, 'motivo': motivo,
            'motivo_rotulo': texto_motivo, 'quando': quando,
            'linhas': linhas, 'subtotal': subtotal, 'desconto': desconto,
            'total': total, 'pecas': pecas, 'avisos': avisos,
            'custo': custo_total if ehVenda else 0.0,
            'lucro': (total - custo_total) if ehVenda else 0.0}


# ---------------------------------------------------------------- cofre
# Sem valor embutido, de proposito. Senha escrita no codigo vai junto para o
# repositorio, e o repositorio pode deixar de ser privado, ser clonado, ou
# aparecer num backup -- e senha vazada nao se "des-vaza".
# Se a variavel nao existir, o cofre simplesmente nao e criado sozinho: a tela
# de Senhas e chaves pede para voce definir uma na primeira vez.
SENHA_MESTRA = os.environ.get('ESTOQUE_SENHA_MESTRA', '')


def derivar_chave(senha: str, salt: bytes) -> Fernet:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=390000)
    key = base64.urlsafe_b64encode(kdf.derive(senha.encode('utf-8')))
    return Fernet(key)


def preparar_cofre():
    """Cria o cofre na primeira vez, SE houver uma senha em ESTOQUE_SENHA_MESTRA.

    Sem a variavel, nao cria nada -- e isso e intencional. A tela de Senhas e
    chaves detecta o cofre inexistente (vault_status devolve configurado=False)
    e pede que voce defina a senha ali, digitando. Assim ela nunca precisa
    existir escrita em lugar nenhum.

    Instalacao que ja tem cofre nao e tocada: sai no primeiro if.
    """
    if cfg_get('vault_salt'):
        return
    if not SENHA_MESTRA:
        return
    salt = secrets.token_bytes(16)
    f = derivar_chave(SENHA_MESTRA, salt)
    cfg_set('vault_salt', base64.b64encode(salt).decode())
    cfg_set('vault_verif', f.encrypt(b'ok').decode())


# ---------------------------------------------------------------- API
class Api:
    def __init__(self):
        self._fernet = None
        self._sync = None
        self._janela = None

    # ------------------------------------------------------------ inicio
    def dashboard(self):
        try:
            con = conectar()
            total = con.execute('SELECT COUNT(*) c FROM itens_bip').fetchone()['c']
            unidades = con.execute('SELECT COALESCE(SUM(quantidade),0) s FROM itens_bip').fetchone()['s']
            n_categorias = con.execute('SELECT COUNT(*) c FROM categorias_bip').fetchone()['c']
            valor = con.execute('SELECT COALESCE(SUM(preco * quantidade),0) v FROM itens_bip').fetchone()['v']

            minimo_padrao = int(cfg_get('estoque_minimo', '2') or 2)

            recentes = [dict(r) for r in con.execute(
                'SELECT i.*, c.nome AS categoria FROM itens_bip i '
                'JOIN categorias_bip c ON c.id = i.categoria_id '
                'ORDER BY i.id DESC LIMIT 6')]

            categorias = [dict(r) for r in con.execute(
                'SELECT c.id, c.nome, COUNT(i.id) AS itens FROM categorias_bip c '
                'LEFT JOIN itens_bip i ON i.categoria_id = c.id '
                'GROUP BY c.id ORDER BY c.nome COLLATE NOCASE LIMIT 8')]

            baixos = [dict(r) for r in con.execute(
                'SELECT i.*, c.nome AS categoria FROM itens_bip i '
                'JOIN categorias_bip c ON c.id = i.categoria_id '
                'WHERE i.quantidade <= CASE WHEN COALESCE(i.minimo,0) > 0 THEN i.minimo ELSE ? END '
                'ORDER BY i.quantidade ASC, i.nome COLLATE NOCASE LIMIT 12', (minimo_padrao,))]

            movimentos = [dict(r) for r in con.execute(
                'SELECT * FROM movimentos ORDER BY id DESC LIMIT 8')]

            duplicados = con.execute(
                'SELECT COUNT(*) c FROM (SELECT categoria_id, codigo FROM itens_bip '
                'GROUP BY categoria_id, codigo HAVING COUNT(*) > 1)').fetchone()['c']

            # O caixa vem junto: faturamento e lucro sao a primeira coisa
            # que o dono da loja quer ver ao abrir o app, nao o ultimo painel.
            caixa = baixas.resumo(con)

            con.close()
            return {'ok': True, 'total': total, 'unidades': unidades,
                    'categorias_qtd': n_categorias, 'valor': valor,
                    'recentes': recentes, 'categorias': categorias,
                    'baixos': baixos, 'movimentos': movimentos,
                    'duplicados': duplicados, 'estoque_minimo': minimo_padrao,
                    'caixa': caixa}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------ consulta
    def bip_buscar(self, filtro):
        """Busca itens bipados por codigo, nome ou categoria."""
        try:
            filtro = (filtro or '').strip()
            if not filtro:
                return {'ok': True, 'itens': []}
            like = f'%{filtro}%'
            con = conectar()
            rows = con.execute(
                'SELECT i.*, c.nome AS categoria FROM itens_bip i '
                'JOIN categorias_bip c ON c.id = i.categoria_id '
                'WHERE i.codigo LIKE ? OR i.ean LIKE ? OR i.codigo_peca LIKE ? '
                '   OR i.nome LIKE ? OR c.nome LIKE ? '
                'ORDER BY c.nome COLLATE NOCASE, i.ordem',
                (like, like, like, like, like)).fetchall()
            con.close()
            return {'ok': True, 'itens': [dict(r) for r in rows]}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def consultar_codigo(self, codigo):
        """
        Consulta exata usada pelo popup do bipador. Retorna todos os registros
        daquele codigo (pode estar em mais de uma categoria) e os totais.
        """
        try:
            codigo = (codigo or '').strip()
            if not codigo:
                return {'ok': False, 'erro': 'Codigo vazio.'}
            con = conectar()
            rows = con.execute(
                'SELECT i.*, c.nome AS categoria FROM itens_bip i '
                'JOIN categorias_bip c ON c.id = i.categoria_id '
                # Acha pelos tres: o que foi bipado, o EAN e o codigo de peca.
                # Assim a mesma peca e encontrada tanto pelo codigo de barras
                # quanto pelo codigo da distribuidora.
                'WHERE i.codigo = ? OR i.ean = ? OR i.codigo_peca = ? '
                'ORDER BY c.nome COLLATE NOCASE', (codigo, codigo, codigo)).fetchall()
            itens = [dict(r) for r in rows]

            historico = []
            if itens:
                historico = [dict(r) for r in con.execute(
                    'SELECT * FROM movimentos WHERE codigo = ? ORDER BY id DESC LIMIT 6', (codigo,))]
            con.close()

            minimo_padrao = int(cfg_get('estoque_minimo', '2') or 2)
            total_un = sum(int(i['quantidade'] or 0) for i in itens)
            valor = sum(float(i['preco'] or 0) * int(i['quantidade'] or 0) for i in itens)

            return {'ok': True, 'codigo': codigo, 'encontrado': bool(itens),
                    'itens': itens, 'total_unidades': total_un, 'valor_total': valor,
                    'historico': historico, 'estoque_minimo': minimo_padrao}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------ categorias
    def bip_categorias(self):
        try:
            con = conectar()
            rows = con.execute(
                'SELECT c.id, c.nome, c.criado_em, COUNT(i.id) AS itens, '
                'COALESCE(SUM(i.quantidade),0) AS unidades, '
                'COALESCE(SUM(i.preco * i.quantidade),0) AS valor '
                'FROM categorias_bip c LEFT JOIN itens_bip i ON i.categoria_id = c.id '
                'GROUP BY c.id ORDER BY c.nome COLLATE NOCASE').fetchall()
            con.close()
            return {'ok': True, 'categorias': [dict(r) for r in rows]}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def bip_itens(self, categoria_id):
        try:
            con = conectar()
            rows = con.execute('SELECT * FROM itens_bip WHERE categoria_id=? ORDER BY ordem',
                               (int(categoria_id),)).fetchall()
            con.close()
            return {'ok': True, 'itens': [dict(r) for r in rows]}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def categoria_renomear(self, cid, nome):
        try:
            nome = (nome or '').strip()
            if not nome:
                return {'ok': False, 'erro': 'Da um nome para a categoria.'}
            con = conectar()
            existe = con.execute('SELECT id FROM categorias_bip WHERE nome=? COLLATE NOCASE AND id<>?',
                                 (nome, int(cid))).fetchone()
            if existe:
                con.close()
                return {'ok': False, 'erro': 'Ja existe uma categoria com esse nome.'}
            con.execute('UPDATE categorias_bip SET nome=? WHERE id=?', (nome, int(cid)))
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def categoria_excluir(self, cid):
        """Apaga a categoria e, junto com ela, as pecas que estavam dentro.

        As pecas somem por CASCADE, sem passar por item_excluir -- por isso a
        caixa de saida e preenchida aqui na mao. Sem isto, elas sumiriam neste
        computador e continuariam vivas nos outros, que e a pior das duas
        situacoes: o catalogo das maquinas se separando em silencio.
        """
        try:
            con = conectar()
            sync.init_sync(con)
            for r in con.execute('SELECT codigo, nome, quantidade FROM itens_bip '
                                 ' WHERE categoria_id=? AND COALESCE(codigo,"") <> ""',
                                 (int(cid),)).fetchall():
                registrar_movimento(con, None, r['codigo'], r['nome'],
                                    -int(r['quantidade'] or 0), 0, 'categoria excluida')
                sync.registrar_exclusao(con, r['codigo'], agora())
            con.execute('DELETE FROM categorias_bip WHERE id=?', (int(cid),))
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------ deploy
    def bip_deploy(self, dados):
        """
        Salva a lista bipada numa categoria nova ou existente.
        Se o codigo JA existe na categoria, SOMA a quantidade em vez de
        criar uma linha nova (era o bug da versao 1.1).
        """
        try:
            itens = (dados or {}).get('itens') or []
            if not itens:
                return {'ok': False, 'erro': 'Nenhum codigo bipado.'}

            con = conectar()
            sync.init_sync(con)      # a caixa de saida do catalogo precisa existir

            if dados.get('categoria_id'):
                cid = int(dados['categoria_id'])
                row = con.execute('SELECT id FROM categorias_bip WHERE id=?', (cid,)).fetchone()
                if not row:
                    con.close()
                    return {'ok': False, 'erro': 'Categoria nao encontrada.'}
            else:
                nome = (dados.get('nome_nova') or '').strip()
                if not nome:
                    con.close()
                    return {'ok': False, 'erro': 'Da um nome para a categoria.'}
                nomes = [r['nome'].casefold() for r in con.execute('SELECT nome FROM categorias_bip')]
                if nome.casefold() in nomes:
                    con.close()
                    return {'ok': False, 'erro': 'Ja existe uma categoria com esse nome. '
                                                 'Use a opcao de categoria existente.'}
                cur = con.execute('INSERT INTO categorias_bip (nome, criado_em) VALUES (?, ?)',
                                  (nome, agora()))
                cid = cur.lastrowid

            ordem = con.execute('SELECT COALESCE(MAX(ordem), 0) m FROM itens_bip WHERE categoria_id=?',
                                (cid,)).fetchone()['m']

            # agrupa a propria lista bipada por codigo antes de gravar
            agrupado = {}
            for item in itens:
                codigo = str(item.get('codigo') or '').strip()
                if not codigo:
                    continue
                alvo = agrupado.setdefault(codigo, {'codigo': codigo, 'nome': '', 'custo': None, 'quantidade': 0})
                alvo['quantidade'] += max(1, int(float(item.get('quantidade') or 1)))
                if (item.get('nome') or '').strip():
                    alvo['nome'] = item['nome'].strip()
                # Entra o valor de COMPRA; o preco de venda o app calcula.
                try:
                    custo = compras.ler_valor(item.get('custo'))
                except (TypeError, ValueError):
                    custo = None
                if custo:
                    alvo['custo'] = custo

            novos = somados = 0
            for codigo, item in agrupado.items():
                atual = con.execute('SELECT * FROM itens_bip WHERE categoria_id=? AND codigo=? '
                                    'ORDER BY id LIMIT 1', (cid, codigo)).fetchone()
                if atual:
                    saldo = int(atual['quantidade'] or 0) + item['quantidade']
                    con.execute(
                        'UPDATE itens_bip SET quantidade=?, '
                        'nome = CASE WHEN ?<>\'\' THEN ? ELSE nome END, '
                        'atualizado_em=? WHERE id=?',
                        (saldo, item['nome'], item['nome'], agora(), atual['id']))
                    if compras.custo_mudou(atual, item['custo']):
                        compras.definir_custo(con, atual['id'], item['custo'], agora)
                    registrar_movimento(con, atual['id'], codigo, item['nome'] or atual['nome'],
                                        item['quantidade'], saldo, 'entrada (deploy)')
                    somados += 1
                else:
                    ordem += 1
                    custo = item['custo'] or 0.0
                    cur = con.execute(
                        'INSERT INTO itens_bip (categoria_id, ordem, codigo, nome, custo, custo_estimado, '
                        'preco, preco_ml, quantidade, criado_em, atualizado_em) '
                        'VALUES (?, ?, ?, ?, ?, 0, ?, 0, ?, ?, ?)',
                        (cid, ordem, codigo, item['nome'], custo,
                         compras.preco_loja(custo, compras.parametros(con)),
                         item['quantidade'], agora(), agora()))
                    registrar_movimento(con, cur.lastrowid, codigo, item['nome'],
                                        item['quantidade'], item['quantidade'], 'cadastro (deploy)')
                    # Peca nova bipada aqui: e o unico cadastro com licenca
                    # para ressuscitar um codigo apagado em outra maquina --
                    # bipar e um ato humano, com a peca na mao.
                    sync.registrar_recadastro(con, codigo, agora())
                    novos += 1

            con.commit()
            con.close()
            return {'ok': True, 'categoria_id': cid, 'salvos': len(agrupado),
                    'novos': novos, 'somados': somados}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------ itens
    def item_ler(self, item_id):
        try:
            con = conectar()
            row = con.execute(
                'SELECT i.*, c.nome AS categoria FROM itens_bip i '
                'JOIN categorias_bip c ON c.id = i.categoria_id '
                'WHERE i.id=?', (int(item_id),)).fetchone()
            if not row:
                con.close()
                return {'ok': False, 'erro': 'Item nao encontrado.'}
            item = dict(row)
            try:
                item['aplicacoes_qtd'] = len(json.loads(item.get('aplicacoes') or '[]'))
            except (TypeError, ValueError):
                item['aplicacoes_qtd'] = 0
            cfg = compras.parametros(con)
            con.close()
            tarifa = item.get('tarifa_ml')
            item['precos'] = compras.precos_de(item.get('custo') or 0, cfg, tarifa)
            item['parametros'] = cfg
            return {'ok': True, 'item': item}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def item_atualizar(self, item_id, nome, custo, quantidade, minimo=None,
                       tarifa_ml='manter', saida='ajuste'):
        """Edita a peca. O terceiro campo e o valor de COMPRA: preco de venda
        nao se digita, ele sai da conta (compras.preco_loja / preco_ml).

        A tarifa fixa do anuncio no Mercado Livre entra aqui tambem, porque e
        o outro numero que so a loja sabe e que muda o preco de la.

        `saida` diz o que fazer quando a quantidade DIMINUI: 'venda' faz a
        baixa pelo funil do dinheiro (entra no faturamento pelo preco
        cadastrado) e 'ajuste' so conserta a contagem. Baixar a quantidade na
        mao e uma saida como qualquer outra, e quem tira do estoque e o unico
        que sabe se aquilo foi vendido ou se sumiu da prateleira."""
        try:
            con = conectar()
            atual = con.execute('SELECT * FROM itens_bip WHERE id=?', (int(item_id),)).fetchone()
            if not atual:
                con.close()
                return {'ok': False, 'erro': 'Item nao encontrado.'}
            qtd = max(0, int(float(quantidade or 0)))
            try:
                custo = compras.ler_valor(custo)
            except (TypeError, ValueError):
                con.close()
                return {'ok': False, 'erro': 'Valor de compra invalido.'}
            mini = int(float(minimo or 0)) if minimo is not None else int(atual['minimo'] or 0)

            # A quantidade fica de fora deste UPDATE: quando a baixa e venda,
            # quem grava o saldo novo e _gravar_baixa, e escrever duas vezes
            # faria a venda sair do estoque duas vezes.
            con.execute('UPDATE itens_bip SET nome=?, minimo=?, atualizado_em=? '
                        'WHERE id=?', ((nome or '').strip(), mini, agora(), int(item_id)))

            cfg = compras.parametros(con)
            if tarifa_ml != 'manter':
                try:
                    tarifa_ml = compras.ler_valor(tarifa_ml)
                except (TypeError, ValueError):
                    con.close()
                    return {'ok': False, 'erro': 'Tarifa do Mercado Livre invalida.'}
                compras.definir_tarifa_ml(con, int(item_id), tarifa_ml, agora, cfg)
            if compras.custo_mudou(atual, custo):
                compras.definir_custo(con, int(item_id), custo, agora, cfg)
            delta = qtd - int(atual['quantidade'] or 0)
            venda = None
            if delta < 0 and saida == 'venda':
                venda = _gravar_baixa(con, 'venda', 'balcao',
                                      [{'id': int(item_id), 'quantidade': -delta}],
                                      origem='edicao')
            else:
                con.execute('UPDATE itens_bip SET quantidade=? WHERE id=?', (qtd, int(item_id)))
                if delta:
                    registrar_movimento(con, int(item_id), atual['codigo'],
                                        (nome or atual['nome']), delta, qtd, 'edicao manual')
            con.commit()
            con.close()
            if venda:
                return {'ok': True, 'venda': {'total': venda['total'],
                                              'lucro': venda['lucro'],
                                              'pecas': venda['pecas']}}
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def item_ajustar(self, item_id, delta, motivo='ajuste', tipo=None):
        """+1 / -1 rapido a partir do popup do bipador.

        O popup tem dois botoes de saida, e nao um: "vendi" e "sumiu/ajuste".
        Parecem a mesma coisa -- os dois tiram uma peca da prateleira -- mas
        so o primeiro e dinheiro. Quando e venda, a baixa vai pelo funil
        comum e ja entra no faturamento pelo preco cadastrado; quando e
        ajuste, nao encosta em valor nenhum.
        """
        try:
            delta = int(delta)
            con = conectar()
            atual = con.execute('SELECT * FROM itens_bip WHERE id=?', (int(item_id),)).fetchone()
            if not atual:
                con.close()
                return {'ok': False, 'erro': 'Item nao encontrado.'}

            if tipo == 'venda' and delta < 0:
                r = _gravar_baixa(con, 'venda', 'balcao',
                                  [{'id': int(item_id), 'quantidade': -delta}],
                                  origem='popup')
                con.commit()
                con.close()
                if not r:
                    return {'ok': False, 'erro': 'Item nao encontrado.'}
                L = r['linhas'][0]
                return {'ok': True, 'quantidade': L['restam'], 'valor': r['total']}

            saldo = max(0, int(atual['quantidade'] or 0) + delta)
            con.execute('UPDATE itens_bip SET quantidade=?, atualizado_em=? WHERE id=?',
                        (saldo, agora(), int(item_id)))
            registrar_movimento(con, int(item_id), atual['codigo'], atual['nome'],
                                delta, saldo, motivo,
                                tipo=('entrada' if delta > 0 else 'ajuste'))
            con.commit()
            con.close()
            return {'ok': True, 'quantidade': saldo}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def item_excluir(self, item_id):
        """Apaga a peca aqui e conta as outras maquinas.

        Apagar vale em todas: estoque a menos custa uma venda perdida,
        estoque a mais custa prometer peca que nao existe. Na duvida, o app
        erra para menos.
        """
        try:
            con = conectar()
            sync.init_sync(con)
            atual = con.execute('SELECT * FROM itens_bip WHERE id=?', (int(item_id),)).fetchone()
            if atual:
                registrar_movimento(con, None, atual['codigo'], atual['nome'],
                                    -int(atual['quantidade'] or 0), 0, 'item excluido')
                # Caixa de saida: apagar sem internet nao pode se perder.
                sync.registrar_exclusao(con, atual['codigo'], agora())
            con.execute('DELETE FROM itens_bip WHERE id=?', (int(item_id),))
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------ manutencao
    def movimentos(self, limite=60):
        try:
            con = conectar()
            rows = con.execute('SELECT * FROM movimentos ORDER BY id DESC LIMIT ?',
                               (int(limite),)).fetchall()
            con.close()
            return {'ok': True, 'movimentos': [dict(r) for r in rows]}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def duplicados_listar(self):
        try:
            con = conectar()
            rows = con.execute(
                'SELECT c.nome AS categoria, i.codigo, COUNT(*) AS linhas, '
                'SUM(i.quantidade) AS unidades, MAX(i.nome) AS nome '
                'FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                'GROUP BY i.categoria_id, i.codigo HAVING COUNT(*) > 1 '
                'ORDER BY linhas DESC, c.nome COLLATE NOCASE').fetchall()
            con.close()
            return {'ok': True, 'grupos': [dict(r) for r in rows]}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def backup_banco(self):
        try:
            destino = os.path.join(
                dir_exe(), 'backups',
                'estoque_%s.db' % datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S'))
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            con = conectar()
            con.execute('PRAGMA wal_checkpoint(FULL)')
            con.close()
            shutil.copy2(DB_PATH, destino)
            return {'ok': True, 'arquivo': destino}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def consolidar_duplicados(self):
        """
        Junta as linhas repetidas do mesmo codigo dentro da mesma categoria,
        somando as quantidades. Faz backup do banco antes de mexer.
        """
        try:
            bkp = self.backup_banco()
            if not bkp.get('ok'):
                return {'ok': False, 'erro': 'Nao consegui fazer o backup: ' + str(bkp.get('erro'))}

            con = conectar()
            grupos = con.execute(
                'SELECT categoria_id, codigo FROM itens_bip '
                'GROUP BY categoria_id, codigo HAVING COUNT(*) > 1').fetchall()

            linhas_removidas = 0
            for g in grupos:
                linhas = con.execute(
                    'SELECT * FROM itens_bip WHERE categoria_id=? AND codigo=? ORDER BY ordem, id',
                    (g['categoria_id'], g['codigo'])).fetchall()
                principal = linhas[0]
                total = sum(int(l['quantidade'] or 0) for l in linhas)
                nome = next((l['nome'] for l in linhas if (l['nome'] or '').strip()), principal['nome'])
                # preco e custo andam juntos: vem os dois da mesma linha
                fonte = next((l for l in linhas if float(l['preco'] or 0) > 0), principal)

                con.execute('UPDATE itens_bip SET quantidade=?, nome=?, preco=?, custo=?, '
                            'custo_estimado=?, atualizado_em=? WHERE id=?',
                            (total, nome, fonte['preco'], fonte['custo'], fonte['custo_estimado'],
                             agora(), principal['id']))
                for extra in linhas[1:]:
                    con.execute('DELETE FROM itens_bip WHERE id=?', (extra['id'],))
                    linhas_removidas += 1
                registrar_movimento(con, principal['id'], g['codigo'], nome, 0, total,
                                    'consolidacao de duplicados')

            # renumera a ordem de cada categoria
            for cat in con.execute('SELECT id FROM categorias_bip').fetchall():
                for n, r in enumerate(con.execute(
                        'SELECT id FROM itens_bip WHERE categoria_id=? ORDER BY ordem, id',
                        (cat['id'],)).fetchall(), start=1):
                    con.execute('UPDATE itens_bip SET ordem=? WHERE id=?', (n, r['id']))

            con.commit()
            con.close()
            indice = tentar_indice_unico()
            return {'ok': True, 'grupos': len(grupos), 'removidas': linhas_removidas,
                    'backup': bkp['arquivo'], 'indice': indice}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def exportar_csv(self):
        try:
            destino = os.path.join(
                dir_exe(), 'exportacoes',
                'estoque_%s.csv' % datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S'))
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            con = conectar()
            rows = con.execute(
                'SELECT c.nome AS categoria, i.ordem, i.codigo, i.nome, i.preco, i.quantidade, '
                'i.preco * i.quantidade AS total, i.minimo, i.criado_em, i.atualizado_em '
                'FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                'ORDER BY c.nome COLLATE NOCASE, i.ordem').fetchall()
            con.close()
            with open(destino, 'w', newline='', encoding='utf-8-sig') as fh:
                w = csv.writer(fh, delimiter=';')
                w.writerow(['Categoria', 'Ordem', 'Codigo', 'Nome', 'Preco', 'Quantidade',
                            'Total', 'Minimo', 'Cadastrado em', 'Atualizado em'])
                for r in rows:
                    w.writerow([r['categoria'], r['ordem'], r['codigo'], r['nome'],
                                f"{float(r['preco'] or 0):.2f}".replace('.', ','),
                                r['quantidade'],
                                f"{float(r['total'] or 0):.2f}".replace('.', ','),
                                r['minimo'], r['criado_em'], r['atualizado_em']])
            return {'ok': True, 'arquivo': destino, 'linhas': len(rows)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def abrir_pasta(self, caminho):
        try:
            alvo = caminho if os.path.isdir(caminho) else os.path.dirname(caminho)
            os.startfile(alvo)  # noqa: S606 - Windows
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def config_ler(self):
        return {'ok': True,
                'estoque_minimo': int(cfg_get('estoque_minimo', '2') or 2),
                'som_bip': cfg_get('som_bip', '1') == '1',
                'db': DB_PATH}

    def config_salvar(self, estoque_minimo, som_bip):
        try:
            cfg_set('estoque_minimo', max(0, int(float(estoque_minimo or 0))))
            cfg_set('som_bip', '1' if som_bip else '0')
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------ cofre
    def vault_status(self):
        """configurado: senha mestra existe | aberto: destrancado nesta sessao"""
        return {'ok': True, 'configurado': bool(cfg_get('vault_salt')),
                'aberto': self._fernet is not None}

    def vault_criar_senha(self, senha):
        try:
            if cfg_get('vault_salt'):
                return {'ok': False, 'erro': 'O cofre ja tem uma senha configurada.'}
            if len((senha or '')) < 4:
                return {'ok': False, 'erro': 'Use uma senha com pelo menos 4 caracteres.'}
            salt = secrets.token_bytes(16)
            f = derivar_chave(senha, salt)
            cfg_set('vault_salt', base64.b64encode(salt).decode())
            cfg_set('vault_verif', f.encrypt(b'ok').decode())
            self._fernet = f
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def vault_abrir(self, senha):
        try:
            salt_b64 = cfg_get('vault_salt')
            verif = cfg_get('vault_verif')
            if not salt_b64 or not verif:
                return {'ok': False, 'erro': 'O cofre ainda nao foi configurado.'}
            f = derivar_chave(senha or '', base64.b64decode(salt_b64))
            try:
                f.decrypt(verif.encode())
            except InvalidToken:
                return {'ok': False, 'erro': 'Senha incorreta.'}
            self._fernet = f
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def vault_bloquear(self):
        self._fernet = None
        return {'ok': True}

    def vault_trocar_senha(self, senha_atual, senha_nova):
        """Recriptografa todas as chaves com a nova senha mestra."""
        try:
            if len((senha_nova or '')) < 6:
                return {'ok': False, 'erro': 'Use uma senha nova com pelo menos 6 caracteres.'}
            salt_b64 = cfg_get('vault_salt')
            verif = cfg_get('vault_verif')
            antigo = derivar_chave(senha_atual or '', base64.b64decode(salt_b64))
            try:
                antigo.decrypt(verif.encode())
            except InvalidToken:
                return {'ok': False, 'erro': 'Senha atual incorreta.'}

            salt = secrets.token_bytes(16)
            novo = derivar_chave(senha_nova, salt)

            con = conectar()
            rows = con.execute('SELECT id, valor_cript FROM chaves').fetchall()
            for r in rows:
                claro = antigo.decrypt(r['valor_cript'].encode())
                con.execute('UPDATE chaves SET valor_cript=? WHERE id=?',
                            (novo.encrypt(claro).decode(), r['id']))
            con.commit()
            con.close()

            cfg_set('vault_salt', base64.b64encode(salt).decode())
            cfg_set('vault_verif', novo.encrypt(b'ok').decode())
            self._fernet = novo
            return {'ok': True, 'chaves': len(rows)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def chave_adicionar(self, nome, valor):
        try:
            if self._fernet is None:
                return {'ok': False, 'erro': 'Cofre bloqueado.'}
            if not (nome or '').strip() or not (valor or '').strip():
                return {'ok': False, 'erro': 'Preencha o nome e a chave.'}
            cript = self._fernet.encrypt(valor.encode('utf-8')).decode()
            con = conectar()
            cur = con.execute('INSERT INTO chaves (nome, valor_cript, criado_em) VALUES (?, ?, ?)',
                              (nome.strip(), cript, agora()))
            con.commit()
            cid = cur.lastrowid
            con.close()
            return {'ok': True, 'id': cid}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def chaves_listar(self):
        try:
            if self._fernet is None:
                return {'ok': False, 'erro': 'Cofre bloqueado.'}
            con = conectar()
            rows = con.execute('SELECT id, nome, criado_em FROM chaves '
                               'ORDER BY nome COLLATE NOCASE').fetchall()
            con.close()
            return {'ok': True, 'chaves': [dict(r) for r in rows]}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def chave_revelar(self, cid):
        try:
            if self._fernet is None:
                return {'ok': False, 'erro': 'Cofre bloqueado.'}
            con = conectar()
            row = con.execute('SELECT valor_cript FROM chaves WHERE id=?', (int(cid),)).fetchone()
            con.close()
            if not row:
                return {'ok': False, 'erro': 'Chave nao encontrada.'}
            return {'ok': True, 'valor': self._fernet.decrypt(row['valor_cript'].encode()).decode('utf-8')}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def chave_excluir(self, cid):
        try:
            if self._fernet is None:
                return {'ok': False, 'erro': 'Cofre bloqueado.'}
            con = conectar()
            con.execute('DELETE FROM chaves WHERE id=?', (int(cid),))
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}


    # -------------------------------------------------------------- checklist
    def checklist_bipar(self, codigo):
        """Uma leitura na aba Checklist: tudo que ajuda a conferir a peca.

        Diferente do popup consultor (rapido) e da tela de venda (minima):
        aqui a pessoa esta na frente da prateleira decidindo se o que ela tem
        na mao bate com o que o sistema diz. Entao vem foto, giro de venda,
        historico de compra e custo -- o retrato inteiro.
        """
        try:
            codigo = (codigo or '').strip()
            if not codigo:
                return {'ok': False, 'erro': 'codigo vazio'}

            con = conectar()
            compras.init_compras(con)
            r = con.execute(
                'SELECT i.*, c.nome AS categoria, c.slug AS categoria_slug '
                '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                ' WHERE i.codigo = ? OR i.ean = ? OR i.codigo_peca = ? '
                ' ORDER BY i.id LIMIT 1', (codigo, codigo, codigo)).fetchone()

            if not r:
                con.close()
                return {'ok': True, 'achou': False, 'codigo': codigo,
                        'ean_valido': catalogo.ean_valido(codigo)}

            item = dict(r)
            item['vendas'] = compras.vendas_recentes(con, item['id'], 30)
            item['compras'] = compras.historico_compras(con, item['id'])
            item['custo_medio'] = compras.custo_medio(con, item['id'])
            item['revisado'] = bool(item.get('revisado'))

            # Margem sobre o valor de compra atual -- o mesmo de onde o preco
            # saiu. So faz sentido quando os dois lados existem.
            item['custo_estimado'] = bool(item.get('custo_estimado'))
            cfg = compras.parametros(con)
            if item.get('custo') and item.get('preco'):
                # Margem depois das taxas, que e a que sobra de verdade. A
                # conta antiga (preco - custo, sobre o custo) ignorava a
                # maquininha e mostrava um numero que nunca chegava no caixa.
                item['margem'] = item['preco'] - item['custo']
                item['margem_pct'] = (compras.margem_real(item['preco'], item['custo'], cfg) or 0) * 100
            else:
                item['margem'] = None
                item['margem_pct'] = None
            item['precos'] = compras.precos_de(item.get('custo') or 0, cfg, item.get('tarifa_ml'))

            item['resumo'] = compras.resumo_revisao(con)
            con.close()
            return {'ok': True, 'achou': True, 'item': item}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def checklist_pendentes(self, limite=300):
        """A fila de revisao, das pecas com mais estoque para as com menos.

        Ordem de propósito: conferir primeiro o que tem mais unidades e mais
        dinheiro parado. Errar numa peca de 29 unidades custa mais que errar
        numa de 1.
        """
        try:
            con = conectar()
            compras.init_compras(con)
            linhas = [dict(r) for r in con.execute(
                'SELECT i.id, i.codigo, i.ean, i.codigo_peca, i.nome, i.preco, '
                '       i.quantidade, i.foto, c.nome AS categoria '
                '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                ' WHERE COALESCE(i.revisado, 0) = 0 '
                ' ORDER BY i.quantidade DESC, i.id LIMIT ?', (int(limite),))]
            conferidas = compras.conferidas_recentes(con)
            resumo = compras.resumo_revisao(con)
            con.close()
            return {'ok': True, 'pendentes': linhas,
                    'conferidas': conferidas, 'resumo': resumo}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def checklist_confirmar(self, item_id, quantidade_contada=None,
                            marcar_revisado=True):
        """Fecha a conferencia de uma peca.

        Se a contagem na mao diferir do sistema, a diferenca entra como
        movimento de ajuste -- e sobe pro site como qualquer outro. Recontagem
        que nao corrige nada nao serve pra nada.
        """
        try:
            con = conectar()
            compras.init_compras(con)
            atual = con.execute('SELECT * FROM itens_bip WHERE id=?',
                                (int(item_id),)).fetchone()
            if not atual:
                con.close()
                return {'ok': False, 'erro': 'peca nao encontrada'}

            ajuste = 0
            if quantidade_contada is not None and str(quantidade_contada).strip() != '':
                contada = max(0, int(quantidade_contada))
                tinha = int(atual['quantidade'] or 0)
                ajuste = contada - tinha
                if ajuste:
                    con.execute('UPDATE itens_bip SET quantidade=?, atualizado_em=? '
                                'WHERE id=?', (contada, agora(), int(item_id)))
                    registrar_movimento(con, int(item_id), atual['codigo'],
                                        atual['nome'], ajuste, contada,
                                        compras.MOTIVO_RECONTAGEM)

            if marcar_revisado:
                compras.marcar_revisado(con, int(item_id), agora)

            con.commit()
            conferidas = compras.conferidas_recentes(con)
            resumo = compras.resumo_revisao(con)
            con.close()
            return {'ok': True, 'ajuste': ajuste, 'resumo': resumo,
                    'conferidas': conferidas}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def checklist_reabrir(self, item_id):
        """Tira o carimbo de conferida e devolve a peca para a fila.

        Para quando a pessoa aperta CONFERIDO na peca errada, ou percebe
        depois que contou mal. O estoque fica como esta -- desfazer aqui o
        ajuste seria inventar uma contagem que ninguem fez.
        """
        try:
            con = conectar()
            compras.init_compras(con)
            compras.reabrir_revisao(con, int(item_id))
            con.commit()
            conferidas = compras.conferidas_recentes(con)
            resumo = compras.resumo_revisao(con)
            con.close()
            return {'ok': True, 'resumo': resumo, 'conferidas': conferidas}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def compra_registrar(self, item_id, lote, fornecedor, data, quantidade, preco):
        """Registra de qual lote a peca veio e por quanto foi comprada."""
        try:
            if not (lote or '').strip():
                return {'ok': False, 'erro': 'informe o lote (nota, pedido, data...)'}

            con = conectar()
            compras.init_compras(con)
            lote_id = compras.lote_garantir(con, lote, fornecedor, data, agora)
            compras.registrar_compra(con, int(item_id), lote_id,
                                     quantidade, preco, agora)
            # Recomprou: o valor pago vira o custo atual da peca, e o preco de
            # venda anda junto. E assim que os custos estimados se corrigem.
            try:
                pago = compras.ler_valor(preco)
            except (TypeError, ValueError):
                pago = None
            if pago:
                compras.definir_custo(con, int(item_id), pago, agora)
            con.commit()

            hist = compras.historico_compras(con, int(item_id))
            medio = compras.custo_medio(con, int(item_id))
            con.close()
            return {'ok': True, 'compras': hist, 'custo_medio': medio}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def lotes_listar(self):
        """Lotes ja usados, para o campo sugerir em vez de exigir digitacao."""
        try:
            con = conectar()
            compras.init_compras(con)
            linhas = [dict(r) for r in con.execute(
                'SELECT l.id, l.nome, l.fornecedor, l.data, '
                '       COUNT(c.id) AS pecas, COALESCE(SUM(c.quantidade),0) AS unidades, '
                '       COALESCE(SUM(c.quantidade * c.preco_compra),0) AS total '
                '  FROM lotes l LEFT JOIN compras c ON c.lote_id = l.id '
                ' GROUP BY l.id ORDER BY l.id DESC LIMIT 60')]
            con.close()
            return {'ok': True, 'lotes': linhas}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def foto_enviar(self, item_id, caminho_arquivo):
        """Sobe a foto da peca e guarda o endereco publico no item.

        O app nao tem a chave de servico -- pede um endereco de envio assinado
        a Edge Function, manda a imagem direto pro Storage e guarda a URL.
        Assim as tres maquinas veem a mesma foto.
        """
        try:
            import mimetypes
            import urllib.request

            caminho_arquivo = (caminho_arquivo or '').strip()
            if not os.path.exists(caminho_arquivo):
                return {'ok': False, 'erro': 'arquivo nao encontrado'}
            if os.path.getsize(caminho_arquivo) > 5 * 1024 * 1024:
                return {'ok': False, 'erro': 'a imagem passa de 5 MB'}

            con = conectar()
            compras.init_compras(con)
            item = con.execute('SELECT codigo FROM itens_bip WHERE id=?',
                               (int(item_id),)).fetchone()
            if not item:
                con.close()
                return {'ok': False, 'erro': 'peca nao encontrada'}
            nome = compras.nome_de_arquivo(item['codigo'], caminho_arquivo)
            con.close()

            cfg = sync.ler_config(dir_exe())
            if not cfg.get('url') or not cfg.get('token'):
                return {'ok': False, 'erro': 'sincronizacao nao configurada'}

            assinatura = sync.enviar(cfg['url'], cfg['token'],
                                     {'acao': 'foto_upload', 'caminho': nome})
            if not assinatura.get('ok'):
                return {'ok': False, 'erro': assinatura.get('erro') or 'sem link de envio'}

            with open(caminho_arquivo, 'rb') as fh:
                dados = fh.read()
            tipo = mimetypes.guess_type(caminho_arquivo)[0] or 'image/jpeg'

            req = urllib.request.Request(assinatura['url'], data=dados, method='PUT')
            req.add_header('Content-Type', tipo)
            req.add_header('x-upsert', 'true')
            with urllib.request.urlopen(req, timeout=120):
                pass

            publica = assinatura['url_publica']
            con = conectar()
            con.execute('UPDATE itens_bip SET foto=?, atualizado_em=? WHERE id=?',
                        (publica, agora(), int(item_id)))
            con.commit()
            con.close()
            return {'ok': True, 'foto': publica}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def escolher_imagem(self):
        """Abre o seletor de arquivos do Windows e devolve o caminho."""
        try:
            import webview
            janelas = webview.windows
            if not janelas:
                return {'ok': False, 'erro': 'janela indisponivel'}
            r = janelas[0].create_file_dialog(
                webview.OPEN_DIALOG, allow_multiple=False,
                file_types=('Imagens (*.jpg;*.jpeg;*.png;*.webp)',))
            if not r:
                return {'ok': True, 'cancelado': True}
            return {'ok': True, 'arquivo': r[0] if isinstance(r, (list, tuple)) else r}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ----------------------------------------------------------- atualizacao
    # ------------------------------------------------------- precificacao
    def precificacao_ler(self):
        """Os parametros de preco e um exemplo pronto, para a tela de Ajustes."""
        try:
            con = conectar()
            cfg = compras.parametros(con)
            pendentes = con.execute(
                'SELECT COUNT(*) FROM itens_bip '
                ' WHERE COALESCE(custo,0) > 0 AND COALESCE(custo_estimado,0) = 0').fetchone()[0]
            estimadas = con.execute(
                'SELECT COUNT(*) FROM itens_bip WHERE COALESCE(custo_estimado,0) = 1').fetchone()[0]
            sem_tarifa = con.execute(
                'SELECT COUNT(*) FROM itens_bip '
                ' WHERE COALESCE(custo,0) > 0 AND COALESCE(custo_estimado,0) = 0 '
                '   AND tarifa_ml IS NULL').fetchone()[0]
            con.close()
            return {'ok': True, 'parametros': cfg,
                    'exemplo': compras.precos_de(100, cfg, 6.25),
                    'com_custo_real': pendentes, 'estimadas': estimadas,
                    'sem_tarifa': sem_tarifa}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def precificacao_salvar(self, parametros):
        """Grava os parametros e refaz os precos de quem tem custo real.

        Peca de custo estimado nao se mexe: o preco dela e o que a loja ja
        praticava, e mudar a margem nao pode reprecificar o catalogo velho
        sem ninguem pedir.
        """
        try:
            con = conectar()
            cfg = compras.salvar_parametros(con, parametros or {})
            refeitos = compras.recalcular_precos(con, agora, cfg)
            con.commit()
            con.close()
            return {'ok': True, 'parametros': cfg, 'refeitos': refeitos}
        except ValueError as e:
            return {'ok': False, 'erro': str(e)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def precificacao_simular(self, custo, tarifa=None):
        """Quanto sairia um custo qualquer, nos dois canais. So calcula."""
        try:
            con = conectar()
            cfg = compras.parametros(con)
            con.close()
            custo = compras.ler_valor(custo) or 0
            tarifa = compras.ler_valor(tarifa)
            return {'ok': True, 'precos': compras.precos_de(custo, cfg, tarifa)}
        except (TypeError, ValueError):
            return {'ok': False, 'erro': 'Valor invalido.'}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------- aplicacoes de veiculo
    def aplicacoes_ler(self, item_id):
        """Em que carros esta peca serve.

        Devolve lista vazia tanto para "nunca preenchido" quanto para
        "preenchido e vazio" -- a tela nao precisa da diferenca. Quem precisa
        dela e a sincronizacao, que so manda para a loja o que foi definido
        aqui.
        """
        try:
            con = conectar()
            compras.init_compras(con)
            r = con.execute('SELECT aplicacoes FROM itens_bip WHERE id=?',
                            (int(item_id),)).fetchone()
            con.close()
            if not r:
                return {'ok': False, 'erro': 'Item nao encontrado.'}
            try:
                lista = json.loads(r['aplicacoes']) if r['aplicacoes'] else []
            except (TypeError, ValueError):
                lista = []
            return {'ok': True, 'aplicacoes': lista if isinstance(lista, list) else []}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def aplicacoes_salvar(self, item_id, aplicacoes):
        """Grava a lista e marca a peca para subir para a loja.

        Linha sem marca nem modelo e lixo e cai fora aqui, nao na loja: o que
        sobe tem que ser o que a pessoa quis dizer.
        """
        try:
            limpas = []
            for a in (aplicacoes or []):
                if not isinstance(a, dict):
                    continue
                item = {k: str(a.get(k) or '').strip()
                        for k in ('brand', 'model', 'version', 'year_start',
                                  'year_end', 'notes')}
                if not (item['brand'] or item['model']):
                    continue
                litros = str(a.get('oil_liters') or '').strip().replace(',', '.')
                if litros:
                    try:
                        valor = float(litros)
                        if valor > 0:
                            item['oil_liters'] = round(valor, 2)
                    except ValueError:
                        pass
                limpas.append(item)

            con = conectar()
            compras.init_compras(con)
            if not con.execute('SELECT 1 FROM itens_bip WHERE id=?',
                               (int(item_id),)).fetchone():
                con.close()
                return {'ok': False, 'erro': 'Item nao encontrado.'}
            con.execute('UPDATE itens_bip SET aplicacoes=?, atualizado_em=? WHERE id=?',
                        (json.dumps(limpas, ensure_ascii=False), agora(), int(item_id)))
            con.commit()
            con.close()
            return {'ok': True, 'aplicacoes': limpas, 'quantas': len(limpas)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # --------------------------------------------- busca por veiculo
    def _pecas_da_busca(self, con):
        return [dict(r) for r in con.execute(
            'SELECT i.id, i.codigo, i.nome, i.quantidade, i.minimo, i.preco, i.custo, '
            '       i.custo_estimado, i.foto, i.aplicacoes, i.aplicacoes_texto, '
            '       c.nome AS categoria '
            '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id')]

    def veiculo_opcoes(self):
        """Marcas e modelos que o campo de busca sugere enquanto se digita."""
        try:
            con = conectar()
            compras.init_compras(con)
            pecas = self._pecas_da_busca(con)
            con.close()
            return {'ok': True, 'marcas': veiculos.opcoes(pecas)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def veiculo_buscar(self, marca, modelo, ano, motor='', modo='vendas'):
        """Peca por carro. Marca, modelo e ano sao obrigatorios; motor, nao.

        `modo` decide o que cada tela pode ver: o balcao recebe o PRECO DE
        VENDA e nunca o custo; o administrador recebe o custo e nunca o preco
        de venda (a loja define o preco pela conta do custo, ver compras).
        """
        try:
            marca = (marca or '').strip()
            modelo = (modelo or '').strip()
            if not marca:
                return {'ok': False, 'erro': 'Escolha a marca.'}
            if not modelo:
                return {'ok': False, 'erro': 'Digite o modelo.'}
            try:
                ano = int(str(ano).strip())
            except (TypeError, ValueError):
                return {'ok': False, 'erro': 'Digite o ano com 4 números, por exemplo 2012.'}
            if not (veiculos.ANO_MIN <= ano <= veiculos.ANO_MAX):
                return {'ok': False,
                        'erro': 'Esse ano não parece certo. Digite 4 números, por exemplo 2012.'}

            con = conectar()
            compras.init_compras(con)
            pecas = self._pecas_da_busca(con)
            con.close()
            certas, sem_ano = veiculos.buscar(pecas, marca, modelo, ano, motor)

            def linha(cl, p):
                saida = {
                    'id': p['id'], 'codigo': p['codigo'],
                    'nome': (p['nome'] or '').strip() or '(sem nome)',
                    'categoria': p['categoria'], 'foto': p['foto'] or '',
                    'quantidade': int(p['quantidade'] or 0),
                    'minimo': int(p['minimo'] or 0),
                    'serve': veiculos.descrever(cl)[:170],
                }
                if modo == 'adm':
                    saida['custo'] = float(p['custo'] or 0)
                    saida['custo_estimado'] = bool(p['custo_estimado'])
                else:
                    saida['preco'] = float(p['preco'] or 0)
                return saida

            return {'ok': True,
                    'certas': [linha(cl, p) for _, cl, p in certas[:300]],
                    'total': len(certas),
                    'sem_ano': [linha(cl, p) for _, cl, p in sem_ano[:100]],
                    'total_sem_ano': len(sem_ano),
                    'marca': veiculos.marca_digitada(marca) or marca}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def peca_ficha(self, item_id, modo='vendas'):
        """O que o popup quadrado mostra: foto, descricao, ficha, quantidade e
        o valor que aquela tela pode ver (preco de venda no balcao, custo no
        administrador)."""
        try:
            con = conectar()
            compras.init_compras(con)
            r = con.execute(
                'SELECT i.id, i.codigo, i.ean, i.nome, i.foto, i.descricao, i.ficha, '
                '       i.quantidade, i.minimo, i.preco, i.custo, i.custo_estimado, '
                '       c.nome AS categoria '
                '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                ' WHERE i.id = ?', (int(item_id),)).fetchone()
            con.close()
            if not r:
                return {'ok': False, 'erro': 'Peça não encontrada.'}
            item = {
                'id': r['id'], 'codigo': r['codigo'], 'ean': r['ean'] or '',
                'nome': (r['nome'] or '').strip() or '(sem nome)',
                'categoria': r['categoria'], 'foto': r['foto'] or '',
                'descricao': (r['descricao'] or '').strip(),
                'ficha': (r['ficha'] or '').strip(),
                'quantidade': int(r['quantidade'] or 0),
                'minimo': int(r['minimo'] or 0),
            }
            if modo == 'adm':
                item['custo'] = float(r['custo'] or 0)
                item['custo_estimado'] = bool(r['custo_estimado'])
            else:
                item['preco'] = float(r['preco'] or 0)
            return {'ok': True, 'item': item}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def peca_textos_salvar(self, item_id, descricao, ficha):
        """Descricao curta e ficha tecnica, editaveis no popup do administrador."""
        try:
            con = conectar()
            compras.init_compras(con)
            cur = con.execute('UPDATE itens_bip SET descricao = ?, ficha = ? WHERE id = ?',
                              ((descricao or '').strip() or None,
                               (ficha or '').strip() or None, int(item_id)))
            con.commit()
            con.close()
            if not cur.rowcount:
                return {'ok': False, 'erro': 'Peça não encontrada.'}
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------------- saidas
    def despesas_listar(self, filtro='', limite=300):
        """Os custos da empresa e os numeros do mes."""
        try:
            con = conectar()
            despesas.init_despesas(con)
            dados = {'ok': True,
                     'resumo': despesas.resumo(con),
                     'despesas': despesas.listar(con, filtro, limite),
                     'categorias': despesas.categorias()}
            con.close()
            return dados
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def despesa_salvar(self, dados, despesa_id=None):
        """Lanca ou edita um custo."""
        try:
            con = conectar()
            despesas.init_despesas(con)
            novo = despesas.salvar(con, dados or {}, agora, despesa_id)
            con.commit()
            con.close()
            return {'ok': True, 'id': novo}
        except ValueError as e:
            return {'ok': False, 'erro': str(e)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def despesa_pagar(self, despesa_id, pago=True):
        """Marca como pago (ou desmarca) sem abrir a janela de edicao."""
        try:
            con = conectar()
            despesas.init_despesas(con)
            despesas.marcar_pago(con, despesa_id, pago, agora)
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def despesa_excluir(self, despesa_id):
        try:
            con = conectar()
            despesas.init_despesas(con)
            despesas.excluir(con, despesa_id)
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ---------------------------------------------------- documento do estoque
    def documento_resumo(self, com_estoque=False, categoria_id=None):
        """O que entraria no documento, para a tela mostrar antes de gerar."""
        try:
            con = conectar()
            compras.init_compras(con)
            dados = documento.resumo(con, bool(com_estoque), categoria_id)
            dados['categorias'] = [dict(r) for r in con.execute(
                'SELECT c.id, c.nome, COUNT(i.id) AS itens '
                '  FROM categorias_bip c LEFT JOIN itens_bip i ON i.categoria_id = c.id '
                ' GROUP BY c.id HAVING itens > 0 ORDER BY c.nome COLLATE NOCASE')]
            con.close()
            dados['ok'] = True
            return dados
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def documento_gerar(self, formato='xlsx', com_estoque=False, categoria_id=None):
        """Escreve o arquivo em exportacoes/ e devolve o caminho."""
        try:
            con = conectar()
            compras.init_compras(con)
            nome_cat = None
            if categoria_id:
                r = con.execute('SELECT nome FROM categorias_bip WHERE id=?',
                                (int(categoria_id),)).fetchone()
                nome_cat = r['nome'] if r else None
            if formato == 'csv':
                arquivo, quantas = documento.gerar_csv(
                    con, dir_exe(), bool(com_estoque), categoria_id, nome_cat)
            else:
                arquivo, quantas = documento.gerar_xlsx(
                    con, dir_exe(), bool(com_estoque), categoria_id, nome_cat)
            con.close()
            return {'ok': True, 'arquivo': arquivo, 'pecas': quantas,
                    'pasta': os.path.dirname(arquivo)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def versao_atual(self):
        return {'ok': True, 'versao': VERSAO, 'compilado': atualizador.congelado()}

    def atualizacao_verificar(self):
        """Pergunta ao servidor se existe versao mais nova que esta."""
        try:
            cfg = sync.ler_config(dir_exe())
            if not cfg.get('url') or not cfg.get('token'):
                return {'ok': False, 'erro': 'sincronizacao nao configurada'}

            r = atualizador.consultar(cfg['url'], cfg['token'], VERSAO)
            r['compilado'] = atualizador.congelado()
            return r
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def atualizacao_instalar(self):
        """Baixa a versao nova, agenda a troca e fecha o app.

        A troca em si acontece depois que este processo morre -- o Windows
        mantem o .exe travado enquanto ele roda. Por isso a janela fecha.
        """
        try:
            if not atualizador.congelado():
                return {'ok': False, 'erro': 'so funciona no aplicativo compilado'}

            cfg = sync.ler_config(dir_exe())
            info = atualizador.consultar(cfg['url'], cfg['token'], VERSAO)
            if not info.get('ok'):
                return {'ok': False, 'erro': info.get('erro') or 'nao consegui consultar'}
            if not info.get('tem_atualizacao'):
                return {'ok': False, 'erro': 'ja esta na versao mais nova'}

            bat = atualizador.instalar(info['url'], info.get('sha256'))

            # Sobe o que estiver na fila antes de morrer: o movimento ja esta
            # gravado no SQLite, mas subir agora evita o site ficar desatualizado
            # durante a troca.
            try:
                if self._sync:
                    self._sync.rodada()
            except Exception:
                pass

            atualizador.executar_troca(bat)

            # O .bat espera este processo morrer para poder trocar o .exe.
            # Fecha a janela num instante -- tempo de a tela mostrar o aviso.
            def _sair():
                import time
                time.sleep(1.5)
                try:
                    if self._janela:
                        self._janela.destroy()
                except Exception:
                    pass
                os._exit(0)

            import threading
            threading.Thread(target=_sair, daemon=True).start()
            return {'ok': True, 'versao': info['versao']}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------------ area do vendedor
    def venda_bipar(self, codigo):
        """Uma leitura na tela de venda. Devolve so o que o balcao precisa ver.

        Diferente do popup consultor, que mostra historico e botoes de ajuste:
        aqui o vendedor precisa de nome, preco e quanto tem. Mais nada.
        """
        try:
            codigo = (codigo or '').strip()
            if not codigo:
                return {'ok': False, 'erro': 'codigo vazio'}

            con = conectar()
            r = con.execute(
                'SELECT i.id, i.codigo, i.nome, i.preco, i.quantidade, i.minimo, i.foto, '
                '       c.nome AS categoria '
                '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                ' WHERE i.codigo = ? OR i.ean = ? OR i.codigo_peca = ? '
                ' ORDER BY i.id LIMIT 1', (codigo, codigo, codigo)).fetchone()
            con.close()

            if not r:
                return {'ok': True, 'achou': False, 'codigo': codigo}
            return {'ok': True, 'achou': True, 'item': dict(r)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def venda_confirmar(self, itens, desconto=0):
        """Fecha a venda do balcao. Passa pelo mesmo funil da aba Baixas.

        Antes daqui saia so estoque; o valor da venda morria na tela. Agora a
        venda do balcao vira uma linha em 'baixas' igual a qualquer outra --
        e por isso o faturamento do dia ja inclui o balcao sem ninguem
        redigitar nada.

        Vender mais do que o sistema registra continua nao sendo bloqueado.
        O caso volta em 'avisos' para aparecer no comprovante.
        """
        try:
            itens = itens or []
            if not itens:
                return {'ok': False, 'erro': 'nenhuma peca na lista'}

            con = conectar()

            # O balcao nao vende alem do estoque. A tela ja segura a
            # quantidade, mas ela foi lida quando a peca entrou na lista: outra
            # maquina pode ter vendido a mesma peca nesse meio tempo, e o
            # estoque de AGORA e o unico que vale. (A aba Baixas continua
            # avisando sem bloquear: la quem registra esta com a peca na mao.)
            pedido = {}
            for bruto in itens:
                iid = int(bruto.get('id') or 0)
                pedido[iid] = pedido.get(iid, 0) + max(1, int(bruto.get('quantidade') or 1))
            excedidos = []
            for iid, qtd in pedido.items():
                atual = con.execute('SELECT nome, codigo, quantidade FROM itens_bip WHERE id=?',
                                    (iid,)).fetchone()
                if atual and qtd > int(atual['quantidade'] or 0):
                    excedidos.append({'id': iid, 'nome': atual['nome'] or atual['codigo'],
                                      'estoque': int(atual['quantidade'] or 0), 'pedido': qtd})
            if excedidos:
                con.close()
                partes = ['%s: só há %d em estoque (a venda pedia %d)'
                          % (x['nome'], x['estoque'], x['pedido']) for x in excedidos]
                return {'ok': False, 'excedidos': excedidos,
                        'erro': 'O estoque mudou. ' + '; '.join(partes) +
                                '. A lista foi ajustada: confira e feche de novo.'}

            r = _gravar_baixa(con, 'venda', 'balcao', itens,
                              desconto=desconto, origem='balcao')
            if not r:
                con.close()
                return {'ok': False, 'erro': 'nenhuma peca valida na lista'}
            con.commit()
            con.close()

            vendidos = [{'nome': L['nome'], 'codigo': L['codigo'],
                         'quantidade': L['quantidade'], 'preco': L['preco'] or 0,
                         'valor': L['valor'] or 0, 'restam': L['restam']}
                        for L in r['linhas']]
            return {'ok': True, 'vendidos': vendidos, 'baixa_id': r['baixa_id'],
                    'subtotal': r['subtotal'], 'desconto': r['desconto'],
                    'total': r['total'], 'pecas': r['pecas'], 'avisos': r['avisos']}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # -------------------------------------------------------------- baixas
    def baixa_motivos(self):
        return {'ok': True, 'motivos': baixas.motivos()}

    def baixa_bipar(self, codigo):
        """Uma leitura na aba Baixas. Mesma consulta enxuta do balcao."""
        return self.venda_bipar(codigo)

    def baixa_confirmar(self, dados):
        """Registra uma baixa inteira: venda (com valor) ou ajuste (sem valor).

        O tipo e escolhido na tela e chega aqui explicito, sem adivinhacao --
        e a diferenca entre "vendi 3" e "a prateleira tinha 3 a menos". As
        duas mexem no estoque igual; so a primeira e faturamento.
        """
        try:
            dados = dados or {}
            tipo = dados.get('tipo') if dados.get('tipo') in ('venda', 'ajuste') else None
            if not tipo:
                return {'ok': False, 'erro': 'diga se foi venda ou ajuste'}

            itens = dados.get('itens') or []
            if not itens:
                return {'ok': False, 'erro': 'nenhuma peca na lista'}

            motivo = (dados.get('motivo') or '').strip()
            validos = {k for k, _ in (baixas.MOTIVOS_VENDA if tipo == 'venda'
                                      else baixas.MOTIVOS_AJUSTE)}
            if motivo not in validos:
                motivo = 'balcao' if tipo == 'venda' else 'contagem'

            con = conectar()
            r = _gravar_baixa(con, tipo, motivo, itens,
                              desconto=dados.get('desconto', 0),
                              observacao=dados.get('observacao', ''),
                              origem='aba')
            if not r:
                con.close()
                return {'ok': False, 'erro': 'nenhuma peca valida na lista'}
            con.commit()
            con.close()
            r['ok'] = True
            return r
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def baixas_resumo(self):
        try:
            con = conectar()
            r = baixas.resumo(con)
            con.close()
            return {'ok': True, 'resumo': r}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def baixas_listar(self, dias=30, tipo='', limite=200):
        try:
            con = conectar()
            lista = baixas.listar(con, dias=dias, tipo=tipo, limite=limite)
            con.close()
            return {'ok': True, 'baixas': lista}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def baixa_detalhe(self, baixa_id):
        try:
            con = conectar()
            d = baixas.detalhe(con, baixa_id)
            con.close()
            if not d:
                return {'ok': False, 'erro': 'baixa nao encontrada'}
            return {'ok': True, 'baixa': d}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def baixa_estornar(self, baixa_id):
        """Desfaz uma baixa: devolve as pecas e tira o valor do faturamento.

        Nao apaga nada. A baixa fica marcada como cancelada e nasce um
        movimento contrario para cada peca -- que sobe para o site como
        qualquer outra entrada. Historico que some e historico que mente.
        """
        try:
            con = conectar()
            cab = con.execute('SELECT * FROM baixas WHERE id=?', (int(baixa_id),)).fetchone()
            if not cab:
                con.close()
                return {'ok': False, 'erro': 'baixa nao encontrada'}
            if int(cab['cancelada'] or 0):
                con.close()
                return {'ok': False, 'erro': 'essa baixa ja foi estornada'}
            if cab['dispositivo']:
                # Venda feita em outro computador: os movimentos que devolvem
                # as pecas ao estoque estao la, nao aqui. Estornar daqui
                # cancelaria o valor e deixaria a peca fora da prateleira.
                con.close()
                return {'ok': False,
                        'erro': 'Essa venda foi registrada em outro computador. '
                                'Estorne nele, e o cancelamento chega aqui sozinho.'}

            itens = con.execute(
                'SELECT * FROM movimentos WHERE baixa_id=? ORDER BY id',
                (int(baixa_id),)).fetchall()

            quando = agora()
            devolvidas = 0
            for m in itens:
                volta = -int(m['delta'] or 0)
                if not volta:
                    continue
                item = con.execute('SELECT * FROM itens_bip WHERE id=?',
                                   (m['item_id'],)).fetchone() if m['item_id'] else None
                if not item:
                    continue                    # peca excluida depois da baixa
                saldo = max(0, int(item['quantidade'] or 0) + volta)
                con.execute('UPDATE itens_bip SET quantidade=?, atualizado_em=? WHERE id=?',
                            (saldo, quando, item['id']))
                registrar_movimento(con, item['id'], m['codigo'], m['nome'],
                                    volta, saldo,
                                    'estorno da baixa #%d' % int(baixa_id),
                                    tipo='entrada')
                devolvidas += volta

            con.execute('UPDATE baixas SET cancelada=1, cancelada_em=? WHERE id=?',
                        (quando, int(baixa_id)))
            # O cancelamento viaja: baixa estornada aqui nao pode continuar
            # somando no faturamento das outras maquinas.
            sync.registrar_baixa(con, int(baixa_id), quando)
            con.commit()
            con.close()
            return {'ok': True, 'devolvidas': devolvidas}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def admin_entrar(self, senha):
        """Libera o modo completo. Usa a senha do cofre -- nao inventa outra.

        Se o cofre ainda nao existe (instalacao nova), entra sem senha: nao
        faz sentido trancar a porta antes de existir uma chave.
        """
        try:
            if not cfg_get('vault_salt'):
                return {'ok': True, 'sem_senha': True}
            return self.vault_abrir(senha)
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # ------------------------------------------------ pecas a completar
    def incompletos(self):
        """As pecas que faltam nome e/ou preco, separadas por ter EAN ou nao.

        A divisao importa porque o caminho de resolver e diferente: com EAN
        da pra procurar a peca pelo codigo de barras em qualquer lugar; sem
        EAN so o codigo da distribuidora identifica, e o cadastro no site
        vai ter que usar esse codigo como referencia.
        """
        try:
            con = conectar()
            linhas = [dict(r) for r in con.execute(
                'SELECT i.id, i.codigo, i.ean, i.codigo_peca, i.nome, i.preco, '
                '       i.custo, i.custo_estimado, '
                '       i.quantidade, c.nome AS categoria, c.slug AS categoria_slug '
                '  FROM itens_bip i JOIN categorias_bip c ON c.id = i.categoria_id '
                ' WHERE COALESCE(i.nome, "") = "" OR COALESCE(i.preco, 0) = 0 '
                ' ORDER BY i.quantidade DESC, i.id')]
            con.close()

            com, sem = [], []
            for it in linhas:
                it['falta_nome'] = not (it['nome'] or '').strip()
                it['falta_preco'] = not it['preco']
                (com if (it['ean'] or '').strip() else sem).append(it)

            return {'ok': True, 'com_ean': com, 'sem_ean': sem,
                    'categorias': [{'slug': s, 'nome': n} for s, n in catalogo.CATEGORIAS_SITE],
                    'unidades_paradas': sum(x['quantidade'] or 0 for x in linhas)}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def item_completar(self, item_id, nome, custo, categoria_slug=None,
                       ean=None, codigo_peca=None):
        """Preenche a peca pela aba de pendencias, numa tacada so.

        O valor que vem e o de COMPRA; o preco de venda sai dele."""
        try:
            con = conectar()
            atual = con.execute('SELECT * FROM itens_bip WHERE id=?', (int(item_id),)).fetchone()
            if not atual:
                con.close()
                return {'ok': False, 'erro': 'Peca nao encontrada.'}

            nome = (nome or '').strip()
            try:
                custo = compras.ler_valor(custo)
            except (TypeError, ValueError):
                con.close()
                return {'ok': False, 'erro': 'Valor de compra invalido.'}

            ean = (ean if ean is not None else (atual['ean'] or '')).strip()
            cpeca = (codigo_peca if codigo_peca is not None else (atual['codigo_peca'] or '')).strip()
            if ean and not catalogo.ean_valido(ean):
                con.close()
                return {'ok': False, 'erro': 'Esse EAN nao passa no digito verificador. '
                                             'Confira, ou deixe como codigo de peca.'}

            cid = atual['categoria_id']
            if categoria_slug:
                row = con.execute('SELECT id FROM categorias_bip WHERE slug=?',
                                  (categoria_slug,)).fetchone()
                if row:
                    cid = row[0]
                else:
                    cur = con.execute(
                        'INSERT INTO categorias_bip (nome, slug, criado_em) VALUES (?,?,?)',
                        (catalogo.NOME_POR_SLUG.get(categoria_slug, categoria_slug),
                         categoria_slug, agora()))
                    cid = cur.lastrowid

            con.execute('UPDATE itens_bip SET nome=?, categoria_id=?, ean=?, '
                        '       codigo_peca=?, atualizado_em=? WHERE id=?',
                        (nome, cid, ean, cpeca, agora(), int(item_id)))
            if compras.custo_mudou(atual, custo):
                compras.definir_custo(con, int(item_id), custo, agora)
            con.commit()
            con.close()
            return {'ok': True}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def abrir_busca(self, codigo, onde='ml'):
        """Abre o navegador procurando este codigo.

        O app nao consegue LER esses sites -- Mercado Livre, Cosmos e afins
        bloqueiam acesso automatizado (403). Mas abrir a busca ja pronta
        transforma "digitar e procurar" em "ler e colar", que com 59 pecas
        pendentes e a diferenca entre uma tarde e vinte minutos.
        """
        try:
            import urllib.parse
            import webbrowser

            codigo = (codigo or '').strip()
            if not codigo:
                return {'ok': False, 'erro': 'codigo vazio'}

            if onde == 'google':
                # Pergunta escrita para o resumo com IA do Google responder de
                # uma vez -- nome e preco juntos -- em vez de devolver uma
                # lista de links para o Raul garimpar.
                busca = codigo + ' ' + PERGUNTA_GOOGLE
                url = 'https://www.google.com/search?q=' + urllib.parse.quote(busca)
            else:
                url = 'https://lista.mercadolivre.com.br/' + urllib.parse.quote(codigo)

            webbrowser.open(url)
            return {'ok': True, 'url': url}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def categoria_sugerir(self, nome):
        """Sugere a categoria pelo nome enquanto o usuario digita."""
        try:
            slug = catalogo.classificar(nome or '')
            return {'ok': True, 'slug': slug,
                    'nome': catalogo.NOME_POR_SLUG.get(slug) if slug else None}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    # -------------------------------------------------- sincronizacao
    def sync_status(self):
        """Resumo pra tela de Ajustes: ligado?, quantos esperando, ultima vez."""
        try:
            con = conectar()
            s = sync.status(con, dir_exe())
            con.close()
            if self._sync is not None:
                s['ultimo_erro'] = self._sync.ultimo_erro
            return {'ok': True, 'sync': s}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def sync_configurar(self, url, token, ativo=True):
        """Guarda endereco e token da loja em sync.json (fora do Git)."""
        try:
            url = (url or '').strip()
            token = (token or '').strip()
            if ativo and not (url and token):
                return {'ok': False, 'erro': 'informe o endereco e o token'}
            cfg = sync.gravar_config(dir_exe(), url, token, ativo)
            return {'ok': True, 'ativo': cfg['ativo']}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def sync_agora(self):
        """Forca uma rodada sem esperar o intervalo. Usado pelo botao.

        Quem clica em "sincronizar agora" quer TUDO agora, entao esta rodada
        inclui o catalogo -- que sozinho so viaja de minuto em minuto.
        """
        try:
            if self._sync is None:
                return {'ok': False, 'erro': 'sincronizacao nao iniciada'}
            houve = self._sync.rodada(forcar_catalogo=True)
            return {'ok': True, 'houve': bool(houve), 'erro_anterior': self._sync.ultimo_erro}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def sync_conferir(self):
        """Pergunta ao site quais peças ele nao tem. Nao mexe em estoque."""
        try:
            con = conectar()
            r = sync.conferir_catalogo(con, dir_exe(), agora)
            con.close()
            return r
        except Exception as e:
            return {'ok': False, 'erro': str(e)}

    def sync_pendencias(self):
        """Codigos bipados que ainda nao existem como produto no site."""
        try:
            con = conectar()
            sync.init_sync(con)
            linhas = [dict(r) for r in con.execute(
                'SELECT p.codigo, p.visto_em, '
                '       COALESCE(i.nome, "") AS nome, '
                '       COALESCE(SUM(i.quantidade), 0) AS quantidade, '
                '       COALESCE(MAX(i.preco), 0) AS preco '
                '  FROM sync_pendencias p '
                '  LEFT JOIN itens_bip i ON i.codigo = p.codigo '
                ' GROUP BY p.codigo ORDER BY quantidade DESC')]
            con.close()
            return {'ok': True, 'pendencias': linhas}
        except Exception as e:
            return {'ok': False, 'erro': str(e)}


# ---------------------------------------------------------------- main
def main():
    # "--verificar": o app ANTIGO abre o .exe recem-baixado so para saber se
    # ele sobe nesta maquina, antes de trocar qualquer coisa. Deixa a prova de
    # vida e sai -- sem janela, sem tocar no banco, sem subir nada pro site.
    if '--verificar' in sys.argv:
        atualizador.registrar_prova('verificado', VERSAO)
        return

    import webview
    init_db()
    preparar_cofre()
    api = Api()

    # Thread de fundo: sobe a fila e traz as vendas do site. Daemon, entao
    # nao segura o app na hora de fechar. Se sync.json nao estiver configurado
    # ela roda em vazio, sem custo e sem erro.
    api._sync = sync.Sincronizador(conectar, dir_exe(), registrar_movimento, agora)
    api._sync.start()

    janela = webview.create_window('Estoque DS %s' % VERSAO,
                          os.path.join(dir_ui(), 'index.html'),
                          js_api=api, width=1280, height=820,
                          min_size=(980, 640), background_color='#0A0A0B')
    api._janela = janela

    # Prova de que a versao subiu inteira. O .bat da atualizacao espera por
    # este arquivo: sem ele, ele entende que a versao nova nao abriu e devolve
    # a anterior sozinho. Fica DEPOIS do banco e da janela de proposito --
    # so aqui da para dizer que o app abriu de verdade.
    atualizador.registrar_prova('abriu', VERSAO)

    webview.start()
    api._sync.parar()


if __name__ == '__main__':
    main()
