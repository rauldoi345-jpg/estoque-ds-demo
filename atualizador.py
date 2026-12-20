# -*- coding: utf-8 -*-
"""
Atualizacao automatica do app.

O PROBLEMA QUE RESOLVE
  Sao tres computadores. Cada correcao minha custava tres extracoes de zip
  feitas a mao, e a chance de uma delas ficar pra tras -- rodando versao
  velha sem ninguem perceber -- so crescia.

COMO FUNCIONA
  O app pergunta a Edge Function qual e a versao publicada. Se for maior que
  a dele, baixa o executavel novo, confere o SHA-256 e se troca.

  O Windows nao deixa sobrescrever um .exe em execucao. Entao o app baixa pro
  lado, escreve um .bat que espera ele morrer, troca os arquivos e reabre. E
  o que todo atualizador faz, e o motivo de a tela "piscar" na atualizacao.

O QUE NUNCA E TOCADO
  estoque.db, sync.json e backups/. A atualizacao troca o PROGRAMA, nunca os
  dados. Se algo der errado no meio, o pior caso e continuar na versao antiga.
"""

import datetime
import hashlib
import io
import json
import os
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request


TIMEOUT = 60

# Provas de vida. A atualizacao so anda quando o .exe novo prova que sobe --
# primeiro num teste antes da troca, depois abrindo de verdade. Um arquivinho
# que ele escreve e o atualizador procura: e a unica coisa que um executavel
# quebrado nao consegue falsificar.
PROVA_VERIFICACAO = 'estoqueds-verificado.flag'
PROVA_ABERTURA = 'estoqueds-abriu.flag'


def caminho_prova(qual):
    """As provas moram na pasta temporaria, nao na do app.

    A pasta do app vive dentro do OneDrive: um arquivinho escrito ali a cada
    abertura viraria sincronizacao para as tres maquinas, sem nenhum motivo.
    """
    nome = PROVA_VERIFICACAO if qual == 'verificado' else PROVA_ABERTURA
    return os.path.join(tempfile.gettempdir(), nome)


def registrar_prova(qual, versao):
    """Chamada pelo proprio app para dizer 'eu subi'. Nunca levanta erro:
    prova de vida que derruba o app seria pior que a doenca."""
    try:
        with io.open(caminho_prova(qual), 'w', encoding='utf-8') as fh:
            fh.write(str(versao))
    except Exception:
        pass


def _versao_em_numeros(v):
    """'3.2.0' -> (3, 2, 0). Compara versao sem depender de texto."""
    partes = []
    for p in str(v or '0').split('.'):
        digitos = ''.join(c for c in p if c.isdigit())
        partes.append(int(digitos or 0))
    while len(partes) < 3:
        partes.append(0)
    return tuple(partes[:3])


def mais_nova(candidata, atual):
    return _versao_em_numeros(candidata) > _versao_em_numeros(atual)


def congelado():
    """True quando roda como .exe. Em modo script nao ha o que trocar."""
    return bool(getattr(sys, 'frozen', False))


def consultar(url, token, versao_atual):
    """Pergunta ao servidor qual versao esta publicada."""
    corpo = json.dumps({'acao': 'versao'}).encode('utf-8')
    req = urllib.request.Request(url, data=corpo, method='POST')
    req.add_header('Content-Type', 'application/json')
    req.add_header('x-bipador-token', token)

    with urllib.request.urlopen(req, timeout=TIMEOUT,
                                context=ssl.create_default_context()) as r:
        d = json.loads(r.read().decode('utf-8'))

    if not d.get('ok'):
        return {'ok': False, 'erro': d.get('erro') or 'resposta sem ok'}

    d['tem_atualizacao'] = bool(d.get('versao')) and mais_nova(d['versao'], versao_atual)
    d['versao_atual'] = versao_atual
    return d


def _baixar(url, destino, esperado_sha=None, progresso=None):
    """Baixa e confere a impressao digital antes de deixar o arquivo valer."""
    sha = hashlib.sha256()
    baixado = 0

    with urllib.request.urlopen(url, timeout=TIMEOUT,
                                context=ssl.create_default_context()) as r:
        total = int(r.headers.get('Content-Length') or 0)
        with open(destino, 'wb') as fh:
            while True:
                pedaco = r.read(262144)
                if not pedaco:
                    break
                fh.write(pedaco)
                sha.update(pedaco)
                baixado += len(pedaco)
                if progresso and total:
                    progresso(baixado, total)

    if esperado_sha and sha.hexdigest().lower() != str(esperado_sha).lower():
        os.remove(destino)
        raise RuntimeError('o arquivo baixado nao confere com a impressao digital '
                           'publicada -- download corrompido ou adulterado')
    return baixado


# O script que faz a troca. Roda depois que o app fecha, porque o Windows
# mantem o .exe travado enquanto ele executa.
TROCA_BAT = r"""@echo off
chcp 65001 >nul
title Atualizando Estoque DS

rem O app roda congelado pelo PyInstaller, e o bootloader dele conversa com o
rem proprio processo-filho por variaveis de ambiente. Elas sao herdadas por
rem tudo que o app abre -- inclusive por este .bat e, daqui, pelo .exe novo.
rem O exe novo entao se acha um processo-filho e exige que o pai seja o mesmo
rem executavel; como o pai e o cmd, ele morria com "Security validation
rem failure: parent process has different executable". Limpar aqui e o que
rem faz o app reabrir como um programa novo em vez de um filho orfao.
set "_PYI_PARENT_PROCESS_LEVEL="
set "_PYI_ARCHIVE_FILE="
set "_PYI_APPLICATION_HOME_DIR="
set "_PYI_SPLASH_IPC="

set "LOG={log}"
echo ===== {quando} ===== > "%LOG%"

echo.
echo   Atualizando o Estoque DS...
echo   Nao feche esta janela.
echo.

rem Espera o app fechar de verdade: os DOIS processos. Em onefile o
rem PyInstaller roda um processo-pai que sobrevive ao filho por um instante,
rem e e ele que ainda segura o .exe. Esperar so o filho era corrida perdida.
set /a tentativas=0
:esperar
tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul
if not errorlevel 1 goto continuar
tasklist /FI "PID eq {ppid}" 2>nul | find "{ppid}" >nul
if errorlevel 1 goto trocar
:continuar
set /a tentativas+=1
if %tentativas% GEQ 60 goto desistir
timeout /t 1 /nobreak >nul
goto esperar

:trocar
echo [%time%] trocando os arquivos >> "%LOG%"
if exist "{prova}" del /F /Q "{prova}" >nul 2>&1
rem guarda a versao antiga: se a nova nao abrir, ela esta aqui do lado
if exist "{alvo}" move /Y "{alvo}" "{backup}" >nul
if errorlevel 1 goto sem_mexer
move /Y "{novo}" "{alvo}" >nul
if errorlevel 1 goto reverter

echo [%time%] abrindo a versao nova >> "%LOG%"
start "" "{alvo}"

rem A troca so vale quando o app novo avisa que abriu de verdade. Sem esta
rem espera, "atualizou" queria dizer so "os arquivos trocaram de lugar" -- e
rem foi exatamente assim que a 3.5.0 deixou a maquina com um app que nao abria.
set /a esperou=0
:aguardar
if exist "{prova}" goto pronto
set /a esperou+=1
if %esperou% GEQ 90 goto reverter
timeout /t 1 /nobreak >nul
goto aguardar

:pronto
echo [%time%] a versao nova abriu -- atualizacao concluida >> "%LOG%"
del /F /Q "{prova}" >nul 2>&1
timeout /t 1 /nobreak >nul
del "%~f0"
exit

:reverter
echo [%time%] a versao nova nao abriu -- voltando para a anterior >> "%LOG%"
taskkill /F /IM "{nome_exe}" >nul 2>&1
timeout /t 2 /nobreak >nul
if exist "{alvo}" del /F /Q "{alvo}" >nul 2>&1
if exist "{backup}" move /Y "{backup}" "{alvo}" >nul
start "" "{alvo}"
echo.
echo   A versao nova nao abriu nesta maquina.
echo   O app voltou sozinho para a versao anterior e esta abrindo.
echo   Seus dados nao foram tocados -- a atualizacao mexe so no programa.
echo.
pause
del "%~f0"
exit

:sem_mexer
echo [%time%] nao consegui mover o .exe atual -- nada foi alterado >> "%LOG%"
echo.
echo   Nao consegui trocar o programa, e por isso nada foi alterado.
echo   O app continua na versao de antes. Feche-o e tente de novo.
echo.
pause
del "%~f0"
exit

:desistir
echo [%time%] o app nao fechou a tempo -- nada foi alterado >> "%LOG%"
echo   O app nao fechou. Feche-o e rode a atualizacao de novo.
pause
del "%~f0"
exit
"""


def verificar_executavel(caminho, espera=40):
    """Abre o .exe recem-baixado so para ver se ele SOBE nesta maquina.

    Nasceu da 3.5.0: o executavel estava perfeito, o SHA-256 batia, e mesmo
    assim ele morria ao ser reaberto pelo atualizador -- porque o problema nao
    estava no arquivo, estava em como ele era aberto. Conferir a impressao
    digital prova que o download veio inteiro; so abrir prova que funciona.

    Descobrir isso ANTES de trocar o app instalado e a diferenca entre uma
    atualizacao que falha e uma maquina que fica sem app.
    """
    pasta = os.path.dirname(caminho)
    prova = caminho_prova('verificado')
    if os.path.exists(prova):
        try:
            os.remove(prova)
        except Exception:
            return False

    try:
        p = subprocess.Popen(
            [caminho, '--verificar'], cwd=pasta,
            env=_ambiente_sem_pyinstaller(),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception:
        # Nem chegou a rodar: arquivo corrompido, truncado ou de outra
        # arquitetura. Reprovado, e sem barulho -- quem chama ja da o recado.
        return False

    limite = time.time() + espera
    while time.time() < limite:
        if os.path.exists(prova):
            break
        if p.poll() is not None:
            break              # saiu; a prova existe ou nao, o loop acaba aqui
        time.sleep(0.25)

    ok = os.path.exists(prova)

    # Travado numa caixa de erro do bootloader e o caso classico: nao saiu
    # sozinho e nao deixou prova. Derruba, senao fica um processo pendurado.
    if p.poll() is None:
        try:
            p.kill()
        except Exception:
            pass
    if ok:
        try:
            os.remove(prova)
        except Exception:
            pass
    return ok


def instalar(url_download, sha256=None, progresso=None):
    """Baixa a versao nova e agenda a troca. O app precisa fechar depois.

    Devolve o caminho do .bat que fara a troca -- quem chama e responsavel
    por encerrar o app, senao o script espera e desiste.
    """
    if not congelado():
        raise RuntimeError('atualizacao automatica so funciona no aplicativo '
                           'compilado (.exe), nao rodando pelo Python')

    alvo = os.path.abspath(sys.executable)
    pasta = os.path.dirname(alvo)
    novo = os.path.join(pasta, 'EstoqueDS.novo.exe')
    backup = os.path.join(pasta, 'EstoqueDS.anterior.exe')

    if os.path.exists(novo):
        os.remove(novo)

    _baixar(url_download, novo, sha256, progresso)

    if not verificar_executavel(novo):
        try:
            os.remove(novo)
        except Exception:
            pass
        raise RuntimeError(
            'a versao baixada nao conseguiu abrir nesta maquina. A '
            'atualizacao foi cancelada antes de tocar no app instalado -- '
            'voce continua na versao atual, funcionando. Avise o Raul.')

    bat = os.path.join(tempfile.gettempdir(), 'estoqueds-atualizar.bat')
    with io.open(bat, 'w', encoding='utf-8') as fh:
        fh.write(TROCA_BAT.format(
            pid=os.getpid(), ppid=os.getppid(), alvo=alvo, novo=novo,
            backup=backup, nome_exe=os.path.basename(alvo),
            prova=caminho_prova('abriu'),
            log=os.path.join(tempfile.gettempdir(), 'estoqueds-atualizacao.log'),
            quando=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    return bat


def _ambiente_sem_pyinstaller():
    """O ambiente atual menos as variaveis internas do PyInstaller.

    Cinto e suspensorio junto com o `set` la do .bat: aqui a heranca nem
    comeca, la ela e desfeita mesmo que alguem abra o script por fora.
    """
    return {k: v for k, v in os.environ.items() if not k.startswith('_PYI')}


def executar_troca(bat):
    """Dispara o script de troca. Depois disto o app deve fechar."""
    subprocess.Popen(['cmd', '/c', 'start', '', '/min', bat],
                     shell=False, close_fds=True,
                     env=_ambiente_sem_pyinstaller(),
                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
