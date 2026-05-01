from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class EstabelecimentoCreate(BaseModel):
    nome: str
    telefone: Optional[str] = None
    endereco: Optional[str] = None
    cidade: str
    comunidade: str
    pais: str = "España"
    website: Optional[str] = None
    email: Optional[str] = None
    horario: Optional[str] = None
    rating: Optional[float] = None
    reviews: Optional[int] = None
    tipo: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    google_maps_url: Optional[str] = None
    observacoes: Optional[str] = None
    palavra_chave: str

class EstabelecimentoRead(EstabelecimentoCreate):
    id: int
    data_scraping: datetime

    class Config:
        from_attributes = True

class ScrapRequest(BaseModel):
    palavra_chave: str
    cidade: str
    comunidade: str
    pais: str = "España"
