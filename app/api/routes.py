from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
import logging
from typing import Optional
from uuid import uuid4
import asyncio

from app.database.db import get_db, Estabelecimento, SessionLocal
from app.api.schemas import ScrapRequest, EstabelecimentoRead
from app.scraper.google_maps import GoogleMapsScraper
from app.scraper.utils import get_todas_comunidades, get_cidades_por_comunidade, get_todas_cidades
from app.export.excel_exporter import ExcelExporter
from app.config import get_settings

router = APIRouter()
logger = logging.getLogger(__name__)
SCRAPE_JOBS: dict[str, dict] = {}


def _build_export_response(
    export_type: str,
    db: Session,
    cidade: Optional[str] = None,
    comunidade: Optional[str] = None,
    palavra_chave: Optional[str] = None,
):
    """
    Centraliza a exportação para suportar GET e POST sem duplicar lógica.
    """
    exporter = ExcelExporter()

    if export_type == "excel":
        filepath = exporter.exportar_dados(
            db=db,
            cidade=cidade,
            comunidade=comunidade,
            palavra_chave=palavra_chave,
        )
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif export_type == "csv":
        filepath = exporter.exportar_csv(
            db=db,
            cidade=cidade,
            comunidade=comunidade,
            palavra_chave=palavra_chave,
        )
        media_type = "text/csv"
    else:
        raise HTTPException(status_code=400, detail="Tipo de exportação inválido")

    if not filepath:
        raise HTTPException(status_code=404, detail="Nenhum dado para exportar")

    return FileResponse(
        path=filepath,
        filename=filepath.split("/")[-1],
        media_type=media_type,
    )


def _append_job_log(job_id: str, message: str) -> None:
    job = SCRAPE_JOBS.get(job_id)
    if not job:
        return
    job.setdefault("logs", [])
    job["logs"].append(message)
    job["logs"] = job["logs"][-200:]
    logger.info("[%s] %s", job_id, message)


def _merge_estabelecimento(existing: Estabelecimento, payload: dict) -> bool:
    """
    Atualiza campos vazios do registro existente com dados novos.
    Retorna True se algum campo foi preenchido.
    """
    changed = False
    campos = [
        "nome",
        "telefone",
        "endereco",
        "cidade",
        "comunidade",
        "pais",
        "website",
        "email",
        "horario",
        "rating",
        "reviews",
        "tipo",
        "latitude",
        "longitude",
        "google_maps_url",
        "observacoes",
        "palavra_chave",
    ]

    for campo in campos:
        novo_valor = payload.get(campo)
        valor_atual = getattr(existing, campo, None)

        if novo_valor is None:
            continue

        if valor_atual in (None, "", 0) and novo_valor not in (None, "", 0):
            setattr(existing, campo, novo_valor)
            changed = True

    return changed


async def _run_scrape_job(job_id: str, payload: ScrapRequest) -> None:
    db = SessionLocal()
    settings = get_settings()

    try:
        SCRAPE_JOBS[job_id]["status"] = "running"
        _append_job_log(job_id, f"Iniciando scraping: {payload.palavra_chave} | {payload.cidade} | {payload.comunidade}")

        scraper = GoogleMapsScraper(
            headless=settings.headless_browser,
            timeout=settings.browser_timeout,
        )

        resultados = await scraper.scrape_simples(
            palavra_chave=payload.palavra_chave,
            cidade=payload.cidade,
            comunidade=payload.comunidade,
            pais=payload.pais,
            log_callback=lambda message: _append_job_log(job_id, message),
        )

        _append_job_log(job_id, f"Playwright retornou {len(resultados)} resultados")

        count = 0
        for idx, resultado in enumerate(resultados, start=1):
            try:
                google_maps_url = resultado.get("google_maps_url")
                telefone = resultado.get("telefone")
                nome = resultado.get("nome")
                cidade = resultado.get("cidade")

                existente = None
                if google_maps_url:
                    existente = db.query(Estabelecimento).filter(
                        Estabelecimento.google_maps_url == google_maps_url
                    ).first()

                if not existente and nome and cidade:
                    filtro = db.query(Estabelecimento).filter(
                        Estabelecimento.nome == nome,
                        Estabelecimento.cidade == cidade,
                    )
                    if telefone:
                        filtro = filtro.filter(Estabelecimento.telefone == telefone)
                    existente = filtro.first()

                if not existente:
                    db.add(Estabelecimento(**resultado))
                    count += 1
                    _append_job_log(job_id, f"[{idx}/{len(resultados)}] salvo: {nome or 'sem nome'}")
                else:
                    if _merge_estabelecimento(existente, resultado):
                        count += 1
                        _append_job_log(job_id, f"[{idx}/{len(resultados)}] atualizado: {nome or 'sem nome'}")
                    else:
                        _append_job_log(job_id, f"[{idx}/{len(resultados)}] duplicado: {nome or 'sem nome'}")
            except Exception as exc:
                _append_job_log(job_id, f"[{idx}/{len(resultados)}] erro ao salvar: {exc}")

        db.commit()

        SCRAPE_JOBS[job_id]["status"] = "done"
        SCRAPE_JOBS[job_id]["result"] = {
            "status": "sucesso",
            "total_encontrados": len(resultados),
            "salvos_no_banco": count,
            "dados": resultados[:10],
        }
        _append_job_log(job_id, "Scraping concluído")
    except Exception as exc:
        db.rollback()
        SCRAPE_JOBS[job_id]["status"] = "error"
        SCRAPE_JOBS[job_id]["error"] = str(exc)
        _append_job_log(job_id, f"Erro no scraping: {exc}")
    finally:
        db.close()

@router.get("/")
async def health():
    """Health check"""
    return {"status": "ok", "message": "API funcionando"}

@router.get("/comunidades")
async def listar_comunidades():
    """Listar todas as comunidades autônomas da Espanha"""
    return {
        "comunidades": get_todas_comunidades()
    }

@router.get("/cidades")
async def listar_cidades_query(comunidade: str = Query(...)):
    """Listar cidades de uma comunidade via query string."""
    cidades = get_cidades_por_comunidade(comunidade)
    if not cidades:
        raise HTTPException(status_code=404, detail="Comunidade não encontrada")
    return {"comunidade": comunidade, "cidades": cidades}

@router.get("/cidades/{comunidade}")
async def listar_cidades(comunidade: str):
    """Listar cidades de uma comunidade"""
    cidades = get_cidades_por_comunidade(comunidade)
    if not cidades:
        raise HTTPException(status_code=404, detail="Comunidade não encontrada")
    return {"comunidade": comunidade, "cidades": cidades}

@router.get("/dados-selects")
async def dados_selects():
    """Retorna dados para preencher selects do frontend"""
    return {
        "comunidades": get_todas_comunidades(),
        "mapa": get_todas_cidades(),
        "pais": "España"
    }

@router.post("/scrape")
async def iniciar_scrape(
    request: ScrapRequest,
):
    """
    Inicia scraping em background e retorna um job_id para acompanhar logs.
    """
    if not request.palavra_chave:
        raise HTTPException(status_code=400, detail="Palavra-chave é obrigatória")
    if not request.cidade:
        raise HTTPException(status_code=400, detail="Cidade é obrigatória")

    job_id = uuid4().hex
    SCRAPE_JOBS[job_id] = {
        "status": "queued",
        "logs": [f"Fila criada para {request.palavra_chave} em {request.cidade}"],
        "result": None,
        "error": None,
    }
    asyncio.create_task(_run_scrape_job(job_id, request))
    return {"status": "aceito", "job_id": job_id}


@router.get("/scrape/jobs/{job_id}")
async def obter_status_scrape(job_id: str):
    job = SCRAPE_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado")
    return {
        "job_id": job_id,
        "status": job["status"],
        "error": job.get("error"),
        "result": job.get("result"),
        "logs": job.get("logs", []),
    }

@router.get("/estabelecimentos")
async def listar_estabelecimentos(
    cidade: Optional[str] = Query(None),
    comunidade: Optional[str] = Query(None),
    palavra_chave: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """
    Listar estabelecimentos com filtros
    """
    query = db.query(Estabelecimento)
    
    if palavra_chave:
        query = query.filter(Estabelecimento.palavra_chave == palavra_chave)
    if cidade:
        query = query.filter(Estabelecimento.cidade == cidade)
    if comunidade:
        query = query.filter(Estabelecimento.comunidade == comunidade)
    
    total = query.count()
    
    estabelecimentos = query.order_by(
        desc(Estabelecimento.data_scraping)
    ).offset(skip).limit(limit).all()
    
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "dados": [est.to_dict() for est in estabelecimentos]
    }

@router.get("/estabelecimentos/{id}")
async def obter_estabelecimento(id: int, db: Session = Depends(get_db)):
    """
    Obter detalhes de um estabelecimento
    """
    est = db.query(Estabelecimento).filter(Estabelecimento.id == id).first()
    if not est:
        raise HTTPException(status_code=404, detail="Estabelecimento não encontrado")
    return est.to_dict()

@router.get("/export/excel")
@router.post("/export/excel")
async def exportar_excel(
    cidade: Optional[str] = Query(None),
    comunidade: Optional[str] = Query(None),
    palavra_chave: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Exportar dados para Excel
    """
    return _build_export_response(
        export_type="excel",
        db=db,
        cidade=cidade,
        comunidade=comunidade,
        palavra_chave=palavra_chave,
    )

@router.get("/export/csv")
@router.post("/export/csv")
async def exportar_csv(
    cidade: Optional[str] = Query(None),
    comunidade: Optional[str] = Query(None),
    palavra_chave: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Exportar dados para CSV
    """
    return _build_export_response(
        export_type="csv",
        db=db,
        cidade=cidade,
        comunidade=comunidade,
        palavra_chave=palavra_chave,
    )

@router.get("/estatisticas")
async def obter_estatisticas(db: Session = Depends(get_db)):
    """
    Obter estatísticas dos dados coletados
    """
    total = db.query(Estabelecimento).count()
    
    by_comunidade = {}
    results = db.query(
        Estabelecimento.comunidade,
        Estabelecimento.cidade
    ).distinct().all()
    
    for comunidade, cidade in results:
        if comunidade not in by_comunidade:
            by_comunidade[comunidade] = []
        if cidade not in by_comunidade[comunidade]:
            by_comunidade[comunidade].append(cidade)
    
    palavras_chave = db.query(Estabelecimento.palavra_chave).distinct().all()
    
    return {
        "total_estabelecimentos": total,
        "por_comunidade": by_comunidade,
        "palavras_chave_buscadas": [p[0] for p in palavras_chave]
    }
