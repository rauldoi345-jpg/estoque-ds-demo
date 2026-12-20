# Estoque DS

Aplicativo de desktop para organizar o estoque de uma loja de autopeças. Nasceu para resolver um problema real: o estoque da Desafio Sound estava espalhado entre caixas, planilhas e a cabeça de quem atendia, e cada venda era um risco de vender peça que não existia.

O app deixa o cadastro, a consulta e a baixa de peças tão rápidos quanto bipar um código de barras.

![Demonstração do Estoque DS](docs/demo.gif)

> Os dados mostrados nas imagens são fictícios, gerados só para a demonstração.

## O que ele faz

- **Cadastro por bipagem:** bipou o mesmo código de novo? A quantidade soma, sem duplicar a peça. No fim, um Deploy salva tudo numa categoria.
- **Consulta instantânea** por código de barras, nome ou categoria.
- **Baixa com motivo:** o que saiu vendido entra no faturamento, o que foi só conserto de contagem mexe no estoque e não encosta no dinheiro.
- **Caixa e custos:** resumo do dia e das saídas.
- **Alerta de estoque baixo** e checklist de recontagem.
- **Separação de EAN e código de peça**, validando o dígito verificador do EAN em vez de confiar no tamanho do número.
- **Exportação** em CSV para marketplaces e para o site da loja.
- **Importador de planilhas** `.xlsx`.
- **Cofre de senhas e chaves** com criptografia (Fernet com chave derivada por PBKDF2), protegido por uma senha mestra.
- **Backup automático** do banco antes de operações que mudam muita coisa.
- Dois perfis de uso: **vendedor** (bipar e vender) e **administrador** (estoque, cadastro e ajustes).

## Telas

| Visão geral | Cadastrar peças |
|---|---|
| ![Visão geral](docs/inicio.png) | ![Cadastrar peças](docs/cadastrar.png) |

| Buscar peça | Registrar venda |
|---|---|
| ![Buscar peça](docs/buscar.png) | ![Registrar venda](docs/venda.png) |

| Categorias | Cofre de senhas |
|---|---|
| ![Categorias](docs/categorias.png) | ![Cofre](docs/cofre.png) |

## Tecnologias

- **Python 3** no backend
- **SQLite** como banco de dados local
- **pywebview** para abrir a interface HTML, CSS e JavaScript como app de desktop
- **cryptography** (Fernet e PBKDF2) para o cofre
- **openpyxl** para importar planilhas
- **PyInstaller** para gerar o `.exe`
- Sincronização opcional com um backend próprio (Supabase), desligada por padrão neste repositório

## Como rodar

Precisa do Python 3.10 ou mais novo.

```bash
git clone https://github.com/rauldoi345-jpg/estoque-ds-demo.git
cd estoque-ds-demo
pip install -r requirements.txt
python app.py
```

Na primeira abertura o banco é criado vazio. No Windows, o `compilar.bat` gera o executável.

## Configuração

O app não traz nenhuma senha, chave ou token no código. Para usar o cofre, a senha mestra é definida por você na primeira vez que ele é aberto (ou pela variável de ambiente `ESTOQUE_SENHA_MESTRA`). A sincronização com um servidor, se você quiser usar, lê as credenciais de um arquivo `sync.json` local que está no `.gitignore` e nunca deve ser enviado ao GitHub.

## Estrutura

```
app.py          backend e API exposta para a interface
baixas.py       vendas e ajustes de estoque
catalogo.py     catálogo e categorias
compras.py      entradas e custos
despesas.py     saídas e despesas
documento.py    geração de documentos
importador.py   importação de planilhas
sync.py         sincronização opcional
ui/             interface (HTML, CSS e JS)
```
