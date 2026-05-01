# Scrapper GM

Sistema em FastAPI para coletar contatos e informações de estabelecimentos no Google Maps, com foco em cidades da Espanha, armazenar os dados em SQLite e exportar os resultados em Excel ou CSV.

## Visao geral

O projeto combina:

- Interface web simples para iniciar buscas e visualizar dados.
- API REST para consulta, scraping e exportacao.
- Scraping automatizado com Playwright.
- Persistencia local em SQLite.
- Exportacao dos resultados para `.xlsx` e `.csv`.

O fluxo principal e:

1. Informar palavra-chave, cidade, comunidade autonoma e pais.
2. Executar o scraping do Google Maps em background.
3. Salvar os resultados no banco local.
4. Consultar os registros pela API ou exportar para Excel/CSV.

## Funcionalidades

- Busca automatizada no Google Maps.
- Captura de:
  - nome
  - telefone
  - endereco
  - cidade
  - comunidade
  - pais
  - website
  - email
  - horario
  - rating
  - numero de avaliacoes
  - tipo
  - latitude
  - longitude
  - URL do Google Maps
  - observacoes
  - palavra-chave pesquisada
- Verificacao de duplicados antes de salvar.
- Atualizacao parcial de registros existentes quando novos campos sao encontrados.
- Listagem de comunidades autonomas e cidades da Espanha a partir do dataset local.
- Exportacao filtrada por cidade, comunidade ou palavra-chave.
- Acompanhamento de jobs de scraping com logs em tempo real via API.

## Tecnologias

- Python 3.11+
- FastAPI
- Uvicorn
- SQLAlchemy
- SQLite
- Playwright
- Pandas
- OpenPyXL
- Jinja2

## Estrutura do projeto

```text
app/
  api/            # Rotas e schemas da API
  database/       # Banco SQLite e modelagem
  export/         # Exportacao para Excel e CSV
  scraper/        # Scraper do Google Maps e utilitarios
data/
  spain_cities    # Dataset para comunidades e cidades
templates/       # Paginas HTML renderizadas pelo FastAPI
Dockerfile
docker-compose.yml
start.sh
requirements.txt
```

## Requisitos

- Python 3.11 ou superior.
- Chromium do Playwright instalado.
- Dependencias de sistema para rodar o navegador em modo headless.

## Instalacao local

1. Crie e ative um ambiente virtual.

```bash
python -m venv .venv
source .venv/bin/activate
```

2. Instale as dependencias.

```bash
pip install -r requirements.txt
```

3. Instale o navegador do Playwright.

```bash
playwright install chromium
```

4. Inicie a aplicacao.

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Executando com Docker

### Docker Compose

```bash
docker compose up --build
```

### Dockerfile

Tambem e possivel buildar a imagem manualmente:

```bash
docker build -t scrapper-gm .
docker run --rm -p 8000:8000 scrapper-gm
```

## Acessando a aplicacao

- Aplicacao web: `http://localhost:8000/`
- Interface de dados: `http://localhost:8000/dados`
- Tela de resultado: `http://localhost:8000/resultado`
- Swagger: `http://localhost:8000/docs`
- Redoc: `http://localhost:8000/redoc`

## Configuracao

As configuracoes sao carregadas com `pydantic-settings` a partir de `.env`, quando existir.

Configuracoes disponiveis em `app/config.py`:

- `database_url`: URL do banco.
- `headless_browser`: executa o navegador sem interface.
- `browser_timeout`: timeout do navegador em milissegundos.
- `delay_between_requests`: intervalo entre requisicoes.
- `debug`: modo de debug.
- `host`: host da aplicacao.
- `port`: porta da aplicacao.

Observacao: o banco local atualmente e criado em `data/scrapper.db` pelo modulo de banco, com SQLite.

Exemplo de `.env`:

```env
HEADLESS_BROWSER=true
BROWSER_TIMEOUT=30000
DEBUG=true
HOST=0.0.0.0
PORT=8000
```

## Como funciona o scraping

O scraper:

1. monta uma busca no Google Maps com os parametros informados;
2. aguarda a lista de resultados renderizar;
3. captura URLs de fichas de estabelecimentos;
4. abre cada ficha individualmente;
5. extrai os detalhes disponiveis;
6. tenta recuperar email a partir do website, quando existir;
7. salva os dados no banco.

Se a primeira estrategia falhar, o sistema tenta uma busca alternativa usando a caixa de pesquisa do Maps.

## Endpoints da API

Base da API: `/api`

### Health check

`GET /api/`

Retorna o status da API.

### Comunidades e cidades

`GET /api/comunidades`

Lista todas as comunidades autonomas disponiveis.

`GET /api/cidades?comunidade=Andalucía`

Lista as cidades de uma comunidade.

`GET /api/cidades/{comunidade}`

Mesma funcao, via path param.

`GET /api/dados-selects`

Retorna dados prontos para preencher selects do frontend.

### Scraping

`POST /api/scrape`

Inicia um job de scraping em background.

Exemplo de payload:

```json
{
  "palavra_chave": "restaurante",
  "cidade": "Valencia",
  "comunidade": "Comunidad Valenciana",
  "pais": "España"
}
```

Resposta:

```json
{
  "status": "aceito",
  "job_id": "..."
}
```

`GET /api/scrape/jobs/{job_id}`

Consulta status, logs, erro e resultado do job.

### Estabelecimentos

`GET /api/estabelecimentos`

Lista registros salvos com filtros opcionais:

- `cidade`
- `comunidade`
- `palavra_chave`
- `skip`
- `limit`

`GET /api/estabelecimentos/{id}`

Retorna um registro especifico.

### Exportacao

`GET /api/export/excel`

`POST /api/export/excel`

Exporta os registros filtrados para Excel.

`GET /api/export/csv`

`POST /api/export/csv`

Exporta os registros filtrados para CSV.

Filtros aceitos:

- `cidade`
- `comunidade`
- `palavra_chave`

### Estatisticas

`GET /api/estatisticas`

Retorna:

- total de estabelecimentos
- distribuicao por comunidade e cidade
- palavras-chave pesquisadas

## Modelo de dados

Cada estabelecimento salvo pode conter:

- `id`
- `nome`
- `telefone`
- `endereco`
- `cidade`
- `comunidade`
- `pais`
- `website`
- `email`
- `horario`
- `rating`
- `reviews`
- `tipo`
- `latitude`
- `longitude`
- `google_maps_url`
- `observacoes`
- `data_scraping`
- `palavra_chave`

## Exportacao

Os arquivos sao gerados na pasta `data/` com nome baseado em:

- filtros aplicados
- data e hora da exportacao

Exemplos:

- `leads_todos_20260501_120000.xlsx`
- `leads_restaurante_Valencia_20260501_120000.csv`

No Excel:

- a primeira aba se chama `Leads`
- colunas sao renomeadas para portugues
- a primeira linha fica congelada
- as colunas sao ajustadas automaticamente

## Interface web

O FastAPI entrega tres paginas HTML:

- `/` - pagina inicial
- `/dados` - visualizacao de dados
- `/resultado` - resultado do scraping

Os templates ficam em `templates/`.

## Persistencia

O banco usa SQLite local em:

```text
data/scrapper.db
```

O schema e criado automaticamente no startup da aplicacao.

## Observacoes importantes

- O scraping depende da estrutura atual do Google Maps, que pode mudar a qualquer momento.
- O Google pode exibir telas de consentimento, captcha ou bloqueios temporarios.
- A captura de email depende da existencia de website e de o email estar publicamente disponivel.
- O processo de scraping roda em background, entao o endpoint `/api/scrape` retorna antes da conclusao.

## Scripts utilitarios

### `start.sh`

Instala dependencias, instala o Chromium do Playwright e sobe a aplicacao.

### `docker-compose.yml`

Define o servico `scraper`, mapeando:

- porta `8000`
- volume `./data`
- volume `./templates`
- volume `./app`

## Licenca

Sem licenca especificada no repositorio. Se quiser publicar ou distribuir o projeto, adicione uma licenca adequada.

