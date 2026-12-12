# Financial

Sistema web de gerenciamento financeiro pessoal, desenvolvido com **Python** e **Django**, com integração ao **PostgreSQL**.

O projeto permite organizar despesas, acompanhar pagamentos e visualizar informações financeiras por meio de categorias e gráficos.

## Índice

- [Funcionalidades](#funcionalidades)
- [Tecnologias](#tecnologias)
- [Capturas de tela](#capturas-de-tela)
- [Requisitos](#requisitos)
- [Instalação e configuração](#instalação-e-configuração)
- [Configuração de e-mail](#configuração-de-e-mail)
- [Despesas recorrentes](#despesas-recorrentes)
- [Automação mensal no Windows](#automação-mensal-no-windows)
- [Testes](#testes)
- [Segurança](#segurança)
- [Autor](#autor)

## Funcionalidades

- Cadastro, autenticação e ativação de usuários por e-mail.
- Solicitação de redefinição de senha por e-mail.
- Gerenciamento de perfil do usuário.
- Cadastro, edição, exclusão e consulta de despesas.
- Controle de despesas pagas e não pagas.
- Organização de despesas por categorias.
- Cadastro de despesas parceladas.
- Cadastro e geração de despesas recorrentes.
- Visualização de informações por gráficos.
- Exportação de dados, incluindo CSV e XLSX.

## Tecnologias

- Python
- Django
- PostgreSQL
- HTML, CSS e JavaScript
- Chart.js
- Pytest e pytest-django
- pytest-cov

## Capturas de tela
### Página inicial
![Dashboard do Financial](docs/images/dashboard.png)

### Controle de Despesas
![Despesas](docs/images/despesas.png)

### Despesas por Categoria
![Categoria](docs/images/categorias.png)

### Nova Despesa

![Nova Despesa](docs/images/nova-despesa.png)

## Requisitos

Antes de iniciar, tenha instalado:

- Python compatível com a versão utilizada no projeto.
- PostgreSQL.
- Git.

## Instalação e configuração

### 1. Clone o repositório

```bash
git clone https://github.com/Gleison-Torres/financial.git
cd financial
```

### 2. Crie e ative o ambiente virtual

No Windows, usando PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Instale as dependências

```bash
python -m pip install -r requirements.txt
```

### 4. Configure as variáveis de ambiente

Copie o arquivo `.env.example` para `.env` e preencha os valores do seu ambiente. Não compartilhe nem envie o arquivo `.env` ao GitHub.

Exemplo para desenvolvimento local:

```env
# Django
SECRET_KEY=sua-chave-secreta
DEBUG=True

# PostgreSQL
DB_NAME=nome_do_banco
DB_USER=usuario_do_banco
DB_PASSWORD=sua_senha
DB_HOST=localhost
DB_PORT=5432

# E-mail - backend de console para desenvolvimento
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=Financial <noreply@localhost>
```

Crie previamente o banco de dados PostgreSQL e informe as credenciais correspondentes no `.env`.

### 5. Execute as migrações

```bash
python manage.py migrate
```

### 6. Inicie o servidor de desenvolvimento

```bash
python manage.py runserver
```

Acesse a aplicação em:

```text
http://127.0.0.1:8000/
```

## Configuração de e-mail

Por padrão, o ambiente de desenvolvimento utiliza o backend de console do Django. As mensagens são exibidas no terminal em vez de serem enviadas de verdade.

Para testar o envio real com Gmail, configure no `.env`:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=seu-endereco@gmail.com
EMAIL_HOST_PASSWORD=sua-senha-de-aplicativo
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=Financial <seu-endereco@gmail.com>
```

Use uma **senha de aplicativo** do Google, quando aplicável. Nunca coloque credenciais reais neste README ou em arquivos versionados.

## Despesas recorrentes

O projeto possui regras de recorrência e gera as ocorrências como despesas. O comando de gerenciamento responsável pela geração é:

```bash
python manage.py generate_recurrences
```

A implementação atual do comando processa o mês corrente. A geração é protegida contra duplicação por meio das regras de unicidade implementadas no projeto.

## Automação mensal no Windows

No ambiente local, o comando pode ser executado automaticamente pelo **Agendador de Tarefas do Windows**.

Configuração utilizada no ambiente de desenvolvimento:

- Frequência: mensal.
- Dia: 1º de cada mês.
- Horário: 00:01.
- Programa/script: caminho completo para o Python da `.venv`, por exemplo:

```text
C:\caminho\para\financial\.venv\Scripts\python.exe
```

- Argumentos:

```text
manage.py generate_recurrences
```

- Iniciar em: caminho completo da pasta do projeto, onde está o `manage.py`.

Nas configurações da tarefa, habilite **Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida**. No ambiente configurado, a tarefa é executada quando o usuário está conectado ao Windows.

> **Importante:** o Agendador de Tarefas do Windows é uma configuração local e não é enviado junto com o código ao publicar o projeto. Em produção, o agendamento deverá ser configurado no servidor ou na plataforma de hospedagem (por exemplo, com Cron em um servidor Linux). O comando atual processa somente o mês corrente; a recuperação automática de vários meses anteriores não está implementada no comando.

## Testes

Execute a suíte de testes com:

```bash
pytest
```

Para executar os testes com relatório de cobertura:

```bash
pytest --cov --cov-report=term-missing
```

Na execução de referência realizada durante o desenvolvimento, foram registrados **264 testes aprovados** e **100% de cobertura**. Esses números podem mudar conforme o projeto evoluir.

## Segurança

- Mantenha o arquivo `.env` fora do controle de versão.
- Não publique senhas, tokens, chaves secretas ou dados pessoais.
- Utilize valores próprios para cada ambiente.
- Em produção, configure `DEBUG=False` e defina os hosts/domínios permitidos em `ALLOWED_HOSTS`.

## Autor

**Gleison Torres**

- GitHub: [Gleison-Torres](https://github.com/Gleison-Torres)

