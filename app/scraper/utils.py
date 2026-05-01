from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "spain_cities"


PROVINCIA_POR_COMUNIDADE = {
    "Andalucía": {"04", "11", "14", "18", "21", "23", "29", "41"},
    "Aragón": {"22", "44", "50"},
    "Asturias": {"33"},
    "Baleares": {"07"},
    "Canarias": {"35", "38"},
    "Cantabria": {"39"},
    "Castilla y León": {"05", "09", "24", "34", "37", "40", "42", "47", "49"},
    "Castilla-La Mancha": {"02", "13", "16", "19", "45"},
    "Cataluña": {"08", "17", "25", "43"},
    "Comunidad Valenciana": {"03", "12", "46"},
    "Extremadura": {"06", "10"},
    "Galicia": {"15", "27", "32", "36"},
    "Madrid": {"28"},
    "Murcia": {"30"},
    "Navarra": {"31"},
    "País Vasco": {"01", "20", "48"},
    "La Rioja": {"26"},
    "Ceuta": {"51"},
    "Melilla": {"52"},
}

TIPOS_ESTABELECIMENTOS = [
    "Restaurante",
    "Bar",
    "Café",
    "Hotel",
    "Hospedaria",
    "Pousada",
    "Loja",
    "Supermercado",
    "Farmácia",
    "Spa",
    "Ginásio",
    "Escritório",
    "Serviço",
    "Outro",
]

ALIASES_COMUNIDADE = {
    "valencia": "Comunidad Valenciana",
    "comunidad valenciana": "Comunidad Valenciana",
    "comunitat valenciana": "Comunidad Valenciana",
    "pais vasco": "País Vasco",
    "país vasco": "País Vasco",
    "cataluna": "Cataluña",
    "catalunya": "Cataluña",
    "andalucia": "Andalucía",
    "aragon": "Aragón",
    "galicia": "Galicia",
    "madrid": "Madrid",
    "murcia": "Murcia",
    "navarra": "Navarra",
    "rioja": "La Rioja",
    "la rioja": "La Rioja",
    "baleares": "Baleares",
    "illes balears": "Baleares",
}


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    return texto.strip().lower()


def _ler_linhas_dataset() -> List[str]:
    if not DATA_FILE.exists():
        return []

    conteudo = DATA_FILE.read_text(encoding="utf-8", errors="ignore")
    inicio = conteudo.find('"data" : [')
    if inicio == -1:
        return []

    bloco = conteudo[inicio:]
    linhas: List[str] = []
    for linha in bloco.splitlines():
        linha = linha.strip()
        if linha.startswith("]"):
            break
        if linha.startswith("[") or linha.startswith(", ["):
            linhas.append(linha)
    return linhas


@lru_cache(maxsize=1)
def _carregar_mapa_comunidades() -> Dict[str, List[str]]:
    comunidades: Dict[str, set[str]] = {nome: set() for nome in PROVINCIA_POR_COMUNIDADE}

    linhas = _ler_linhas_dataset()
    for linha in linhas:
        campos = re.findall(r'"([^"]*)"', linha)
        if len(campos) < 2:
            continue

        cidade = campos[-2].strip()
        provincia = campos[-1].strip().zfill(2)
        if not cidade:
            continue

        comunidade = next(
            (nome for nome, provincias in PROVINCIA_POR_COMUNIDADE.items() if provincia in provincias),
            None,
        )
        if comunidade:
            comunidades[comunidade].add(cidade)

    return {comunidade: sorted(cidades) for comunidade, cidades in comunidades.items() if cidades}


def _resolver_comunidade(comunidade: str) -> str | None:
    mapa = _carregar_mapa_comunidades()
    if comunidade in mapa:
        return comunidade

    normalizada = _normalizar(comunidade)
    alias = ALIASES_COMUNIDADE.get(normalizada)
    if alias:
        return alias

    for nome in mapa:
        if _normalizar(nome) == normalizada:
            return nome
    return None


def get_cidades_por_comunidade(comunidade: str) -> list:
    """Retorna lista de cidades de uma comunidade."""
    nome = _resolver_comunidade(comunidade)
    if not nome:
        return []
    return _carregar_mapa_comunidades().get(nome, [])


def get_todas_comunidades() -> list:
    """Retorna todas as comunidades autônomas."""
    return sorted(_carregar_mapa_comunidades().keys())


def get_todas_cidades() -> dict:
    """Retorna mapa de comunidades e cidades."""
    return _carregar_mapa_comunidades()
