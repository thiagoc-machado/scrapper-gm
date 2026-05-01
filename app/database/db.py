from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Float, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os
from pathlib import Path

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE_PATH = os.path.join(BASE_DIR, "data", "scrapper.db")
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

Path(os.path.dirname(DATABASE_PATH)).mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Estabelecimento(Base):
    __tablename__ = "estabelecimentos"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(255), index=True)
    telefone = Column(String(20), nullable=True)
    endereco = Column(String(500), nullable=True)
    cidade = Column(String(100), index=True)
    comunidade = Column(String(100), index=True)
    pais = Column(String(50), default="España")
    website = Column(String(500), nullable=True)
    email = Column(String(255), nullable=True)
    horario = Column(Text, nullable=True)
    rating = Column(Float, nullable=True)
    reviews = Column(Integer, nullable=True)
    tipo = Column(String(100), nullable=True)  # restaurante, hotel, etc
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    google_maps_url = Column(String(500), nullable=True)
    observacoes = Column(Text, nullable=True)
    data_scraping = Column(DateTime, default=datetime.utcnow, index=True)
    palavra_chave = Column(String(255), index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "telefone": self.telefone,
            "endereco": self.endereco,
            "cidade": self.cidade,
            "comunidade": self.comunidade,
            "pais": self.pais,
            "website": self.website,
            "email": self.email,
            "horario": self.horario,
            "rating": self.rating,
            "reviews": self.reviews,
            "tipo": self.tipo,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "google_maps_url": self.google_maps_url,
            "observacoes": self.observacoes,
            "data_scraping": self.data_scraping.isoformat() if self.data_scraping else None,
            "palavra_chave": self.palavra_chave,
        }

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
