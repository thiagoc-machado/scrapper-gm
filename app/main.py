from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
import logging
from pathlib import Path

from app.database.db import init_db
from app.api import routes

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Inicializar aplicação
app = FastAPI(
    title="Scraper Google Maps",
    description="API para scraping automático do Google Maps na Espanha",
    version="1.0.0"
)

# Configurar templates
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Incluir rotas da API
app.include_router(routes.router, prefix="/api", tags=["api"])

@app.on_event("startup")
async def startup_event():
    """Inicializar banco de dados"""
    logger.info("Iniciando aplicação...")
    init_db()
    logger.info("Banco de dados inicializado")

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Página inicial"""
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/dados", response_class=HTMLResponse)
async def dados(request: Request):
    """Página de visualização de dados"""
    return templates.TemplateResponse("dados.html", {"request": request})

@app.get("/resultado", response_class=HTMLResponse)
async def resultado(request: Request):
    """Página de resultado de scraping"""
    return templates.TemplateResponse("resultado.html", {"request": request})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
