<<<<<<< HEAD
# Painel de clientes e simulação de campanhas

Aplicação web local em Flask para extrair dados de clientes e carrinhos da
[DummyJSON](https://dummyjson.com/), classificá-los em trilhas de comunicação e
simular as mensagens do dia. O painel também mantém um histórico das simulações.

> **Importante:** as campanhas são apenas simuladas. A aplicação registra uma
> representação da requisição para o Botmaker, mas não envia mensagens nem faz
> chamadas à API do Botmaker.

## Funcionalidades

- Extração de clientes e carrinhos da DummyJSON usando `?limit=0` para solicitar
  todos os registros, sem truncar a lista paginada ([documentação de usuários](https://dummyjson.com/docs/users),
  [documentação de carrinhos](https://dummyjson.com/docs/carts)).
- Armazenamento de arquivos JSON minimizados em `data/raw/` e remoção automática
  dos arquivos mais antigos conforme o período de retenção configurado.
- Consolidação dos dados em SQLite e atualização dos clientes e compras
  existentes.
- Painel com busca, filtro por trilha e resumo de clientes e compras.
- Simulação das mensagens do dia, com histórico persistido e prevenção de
  duplicidade por cliente e data.
- Agendamento opcional das simulações com APScheduler.
- API para consultar e registrar simulações; credenciais em snapshots são
  ocultadas antes de serem armazenadas.

## Requisitos

- Python 3.10 ou superior.
- Acesso à internet para consultar a DummyJSON durante a extração.

## Instalação e execução

No PowerShell, a partir da pasta do projeto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

Abra [http://127.0.0.1:5000](http://127.0.0.1:5000) no navegador. A aplicação
opera somente em ambiente local. Para encerrar o servidor, use `Ctrl+C`.

Em Linux ou macOS, a ativação do ambiente virtual é:

```bash
source .venv/bin/activate
```

## Primeiro uso

1. Inicie a aplicação e abra o painel no navegador.
2. Use **Extrair dados** para buscar os clientes e carrinhos da DummyJSON. A
   extração grava os arquivos minimizados em `data/raw/` e atualiza o banco.
3. Consulte os clientes e suas trilhas no painel. Você pode pesquisar por nome
   e filtrar por trilha.
4. Use **Simular envios de hoje** para registrar as simulações e consultar o
   histórico. Repetir a ação no mesmo dia não cria duplicatas. As três mensagens
   de cada trilha são alternadas dia a dia.

As trilhas são atribuídas nesta ordem:

| Trilha | Regra |
|---|---|
| Alto valor (`high_value`) | Total comprado igual ou superior a R$ 10.000 |
| Compra em quantidade (`volume`) | 15 itens ou mais, se não for alto valor |
| Incentivo (`incentive`) | Total comprado abaixo de R$ 1.000, se não atender às regras anteriores |
| Público jovem (`young`) | Menos de 30 anos, se não atender às regras anteriores |
| Geral (`general`) | Demais clientes |

## Agendamento semanal (opcional)

O enunciado pede mensagens semanais. Para isso, o agendador roda em um processo
separado e executa a simulação na data e horário configurados:

```powershell
flask --app run.py run-scheduler
```

Por padrão, a simulação é executada às segundas-feiras às 09:00 no fuso
`America/Sao_Paulo`. O botão permite simular manualmente a data de hoje; o
agendador continua no ciclo semanal. Ajuste dia, horário e fuso pelas variáveis
de ambiente abaixo. Para encerrar o agendador, use `Ctrl+C`.

## Configuração

As configurações podem ser definidas em um arquivo `.env` na raiz do projeto ou
no ambiente em que a aplicação é iniciada.

| Variável | Padrão | Descrição |
|---|---|---|
| `SECRET_KEY` | `development-key` | Chave Flask; defina uma chave própria fora de desenvolvimento. |
| `DATABASE_URL` | `sqlite:///database.sqlite` | URI do banco SQLAlchemy. Por padrão, o SQLite fica em `instance/database.sqlite`. |
| `SCHEDULE_DAY_OF_WEEK` | `mon` | Dia da semana para o agendador (formato APScheduler, por exemplo `mon`). |
| `SCHEDULE_HOUR` | `9` | Hora da execução semanal, de 0 a 23. |
| `SCHEDULE_MINUTE` | `0` | Minuto da execução, de 0 a 59. |
| `SCHEDULE_TIMEZONE` | `America/Sao_Paulo` | Fuso horário usado no agendamento e para determinar a data da simulação. |
| `RAW_DATA_RETENTION_DAYS` | `30` | Retenção mínima dos arquivos JSON brutos, em dias. |
| `BOTMAKER_ACCESS_TOKEN` | vazio | Usado somente para montar o snapshot demonstrativo da requisição. |
| `BOTMAKER_CHANNEL_ID` | vazio | Usado somente no snapshot demonstrativo. |
| `BOTMAKER_INTENT_ID` | vazio | Usado somente no snapshot demonstrativo. |

Não publique credenciais reais no GitHub. O token vem de `BOTMAKER_ACCESS_TOKEN`
e é ocultado no histórico. A integração é apenas representativa: não há chamada
real nem envio de mensagem.

### Formato da requisição simulada (Botmaker)

O snapshot registra os campos da ação **Trigger intent** da API do Botmaker:

- Método: `POST`
- Endpoint: `https://api.botmaker.com/v2.0/chats-actions/trigger-intent`
- Cabeçalhos: `Content-Type: application/json` e `access-token` (lido do
  ambiente e ocultado no histórico)
- Corpo: `chat.channelId`, `chat.contactId`, `intentIdOrName` e `variables`,
  incluindo `campaign_message`

A documentação oficial está disponível no [portal de desenvolvedores Botmaker](https://developers.botmaker.com/).
Como os dados da DummyJSON não contêm o identificador do contato do Botmaker,
`contactId` é representado por `{{BOTMAKER_CONTACT_ID}}`; os identificadores de
canal e intent também usam placeholders quando não configurados. Portanto, o
snapshot demonstra a estrutura da API, mas não é uma requisição pronta para
envio.

Exemplo do snapshot salvo no histórico (o token real nunca é incluído):

```json
{
  "method": "POST",
  "url": "https://api.botmaker.com/v2.0/chats-actions/trigger-intent",
  "headers": {
    "Content-Type": "application/json",
    "access-token": "[REDACTED]"
  },
  "body": {
    "chat": {
      "channelId": "{{BOTMAKER_CHANNEL_ID}}",
      "contactId": "{{BOTMAKER_CONTACT_ID}}"
    },
    "intentIdOrName": "{{BOTMAKER_INTENT_ID}}",
    "variables": {
      "campaign_message": "Olá, Ana! Confira as novidades da semana."
    }
  }
}
```

## API

Todas as rotas são restritas a solicitações locais.

### Consultar histórico

```http
GET /api/simulations?limit=20&offset=0
```

`limit` deve estar entre 1 e 100; `offset` deve ser maior ou igual a zero. A
resposta inclui `items`, `total`, `limit` e `offset`.

### Registrar simulações

```http
POST /api/simulations
Content-Type: application/json
```

Exemplo de corpo:

```json
{
  "simulations": [
    {
      "client_name": "Ana Cliente",
      "trail": "high_value",
      "message": "Olá, Ana! Confira as novidades da semana.",
      "request": {
        "method": "POST",
        "headers": {
          "access-token": "valor ocultado ao salvar"
        }
      }
    }
  ]
}
```

O campo `request` é opcional. A lista deve conter de 1 a 500 simulações e cada
item deve informar `client_name`, `trail` e `message`. Chaves de autenticação
reconhecidas são substituídas por `[REDACTED]` antes de persistir o snapshot.

### Simular envios de hoje

```http
POST /api/simulations/today
```

Registra uma mensagem por cliente ativo para a data atual no fuso configurado,
retorna a data (`cycle_key`) e os itens criados. A mensagem da trilha avança
diariamente entre as três opções. A rota **não envia** as mensagens; chamadas
repetidas na mesma data não criam duplicatas.

## Testes

Execute a suíte com:

```powershell
python -m pytest
```

Os testes cobrem extração e minimização de dados, painel, persistência,
agendamento, simulações e histórico da API.

## Estrutura do projeto

```text
app/
  services/       Extração, painel, persistência, agendamento e simulação
  static/         CSS e JavaScript do painel
  templates/      Página do dashboard
  models.py       Modelos SQLAlchemy
  routes.py       Rotas web e API
data/raw/         Snapshots minimizados da extração
instance/         Banco SQLite padrão
tests/            Testes automatizados
run.py            Inicialização da aplicação
requirements.txt  Dependências Python
```
=======
# automacao
>>>>>>> 159cd31f7dea6b35f6d2b4107d0c211f0c3a0957
