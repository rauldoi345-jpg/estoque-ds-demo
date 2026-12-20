@echo off
REM ===========================================================
REM  Estoque DS - gera o EstoqueDS.exe a partir do codigo fonte
REM  Basta dar dois cliques neste arquivo.
REM ===========================================================
cd /d "%~dp0"

echo.
echo  [1/3] Conferindo dependencias...
python -m pip install --quiet --upgrade pywebview cryptography pyinstaller
if errorlevel 1 goto erro

echo  [2/3] Compilando (demora alguns minutos)...
REM  sync / catalogo / importador entram sozinhos (sao importados no topo do
REM  app.py). O openpyxl NAO: ele e importado la dentro do importador, so na
REM  hora de abrir um .xlsx, e o PyInstaller nao enxerga import tardio.
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name EstoqueDS ^
    --icon "ds.ico" ^
    --add-data "ui;ui" ^
    --add-data "dados;dados" ^
    --hidden-import veiculos ^
    --hidden-import openpyxl ^
    --hidden-import sync ^
    --hidden-import catalogo ^
    --hidden-import importador ^
    app.py
if errorlevel 1 goto erro

echo  [3/3] Copiando o executavel para a pasta do app...
copy /Y "dist\EstoqueDS.exe" "EstoqueDS.exe" >nul
if errorlevel 1 goto erro

echo.
echo  PRONTO! O EstoqueDS.exe foi atualizado.
echo.
pause
exit /b 0

:erro
echo.
echo  DEU ERRO na compilacao. Leia a mensagem acima.
echo.
pause
exit /b 1
