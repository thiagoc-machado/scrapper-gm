#!/bin/bash

# Criar diretório de dados se não existir
mkdir -p data

# Instalar dependências
pip install -r requirements.txt

# Instalar navegadores Playwright
playwright install chromium

# Iniciar aplicação
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
