"""Recomendador por reglas: puntúa cada corte del catálogo según el análisis del cliente."""
from __future__ import annotations

import json
import unicodedata
from functools import lru_cache

from .config import CATALOG_PATH
from .face_analysis import FORMA_ETIQUETA

HAIR_TYPES = ("liso", "ondulado", "crespo")
STYLES = ("clasico", "moderno")
STYLE_LABEL = {"clasico": "clásico", "moderno": "moderno"}
DENSIDAD_ORDEN = {"baja": 0, "media": 1, "alta": 2}


def normalize(value: str | None) -> str:
    """'Clásico ' -> 'clasico' (sin tildes, minúsculas, sin espacios)."""
    if not value:
        return ""
    sin_tildes = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.strip().lower()


def parse_hair_type(value: str | None) -> str:
    hair = normalize(value)
    if hair not in HAIR_TYPES:
        raise ValueError(f"Tipo de pelo inválido: {value!r}. Usa uno de: {', '.join(HAIR_TYPES)}.")
    return hair


def parse_style(value: str | None) -> str | None:
    """Estilo preferido; vacío o 'sin preferencia' devuelve None."""
    style = normalize(value)
    if style in {"", "ninguno", "sin preferencia", "cualquiera", "none"}:
        return None
    if style not in STYLES:
        raise ValueError(f"Estilo inválido: {value!r}. Usa 'clasico', 'moderno' o déjalo vacío.")
    return style


@lru_cache(maxsize=1)
def load_catalog() -> tuple[dict, ...]:
    with open(CATALOG_PATH, encoding="utf-8") as fh:
        return tuple(json.load(fh))


def get_cut(cut_id: str) -> dict | None:
    return next((c for c in load_catalog() if c["id"] == cut_id), None)


def _razon_rostro(valor: int, forma: str) -> str:
    etiqueta = FORMA_ETIQUETA.get(forma, forma).lower()
    if valor >= 3:
        return f"Favorece mucho el rostro {etiqueta}"
    if valor == 2:
        return f"Le va bien al rostro {etiqueta}"
    if valor == 1:
        return f"Funciona con el rostro {etiqueta}"
    if valor == 0:
        return f"Neutral para el rostro {etiqueta}"
    return f"No es lo ideal para el rostro {etiqueta}"


def score_cut(cut: dict, analysis: dict, hair_type: str, style_pref: str | None) -> tuple[int, list[str]] | None:
    """Devuelve (puntaje, razones) o None si el corte no aplica a este tipo de pelo."""
    if hair_type not in cut["tipos_pelo"]:
        return None  # filtro duro

    forma = analysis["face_shape"]
    densidad = analysis["densidad"]
    valor_rostro = int(cut["rostros"].get(forma, 0))

    score = valor_rostro * 2
    razones = [_razon_rostro(valor_rostro, forma)]

    if DENSIDAD_ORDEN[densidad] < DENSIDAD_ORDEN[cut["densidad_min"]]:
        score -= 3
        razones.append(f"Pide densidad {cut['densidad_min']} y el pelo del cliente tiene densidad {densidad}")

    if densidad == "baja" and cut.get("bueno_poca_densidad"):
        score += 2
        razones.append("Disimula la poca densidad del pelo")

    if analysis.get("frente") == "amplia" and cut.get("cubre_entradas"):
        score += 2
        razones.append("Cubre la frente amplia o las entradas")

    if style_pref and cut.get("estilo") == style_pref:
        score += 1
        razones.append(f"Coincide con el estilo {STYLE_LABEL[style_pref]} que prefiere")

    razones.append(f"Apto para pelo {hair_type}")
    return score, razones


def recommend(analysis: dict, hair_type: str, style_pref: str | None = None, top_n: int = 3) -> list[dict]:
    """Top N de cortes con su puntaje y la lista de razones en español."""
    hair_type = parse_hair_type(hair_type)
    style_pref = parse_style(style_pref)

    puntuados = []
    for orden, cut in enumerate(load_catalog()):
        resultado = score_cut(cut, analysis, hair_type, style_pref)
        if resultado is None:
            continue
        score, razones = resultado
        puntuados.append((score, orden, cut, razones))

    # Mayor puntaje primero; en empate gana el que va antes en el catálogo
    puntuados.sort(key=lambda t: (-t[0], t[1]))
    return [
        {
            "id": cut["id"],
            "nombre": cut["nombre"],
            "descripcion": cut["descripcion"],
            "estilo": cut["estilo"],
            "score": score,
            "razones": razones,
        }
        for score, _, cut, razones in puntuados[:top_n]
    ]
