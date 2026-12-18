"""API de Barber AI (FastAPI).

Levantar:  uvicorn app.main:app --host 0.0.0.0 --port 8000
Docs:      http://localhost:8000/docs
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import io
import logging
import secrets
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from . import __version__
from .config import settings
from .face_analysis import get_analyzer, load_image
from .generator import get_generator
from .recommender import get_cut, load_catalog, parse_hair_type, parse_style, recommend

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("barber_ai.api")

MAX_FOTO_BYTES = 25 * 1024 * 1024


# ════════════════════ Sesiones en memoria (nada de fotos en disco) ════════════════════
class SessionStore:
    def __init__(self, ttl_seconds: int):
        self.ttl = ttl_seconds
        self._data: dict[str, dict] = {}
        self._lock = threading.Lock()

    def create(self, payload: dict) -> str:
        sid = secrets.token_urlsafe(16)
        with self._lock:
            self._data[sid] = {**payload, "created": time.time()}
        return sid

    def get(self, sid: str) -> dict | None:
        self.purge()
        with self._lock:
            return self._data.get(sid)

    def delete(self, sid: str) -> bool:
        with self._lock:
            return self._data.pop(sid, None) is not None

    def purge(self) -> int:
        limite = time.time() - self.ttl
        with self._lock:
            vencidas = [sid for sid, s in self._data.items() if s["created"] < limite]
            for sid in vencidas:
                del self._data[sid]
        return len(vencidas)

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


sessions = SessionStore(ttl_seconds=settings.session_ttl_min * 60)


async def _purge_loop() -> None:
    while True:
        await asyncio.sleep(60)
        borradas = sessions.purge()
        if borradas:
            log.info("Sesiones vencidas borradas: %d", borradas)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_purge_loop())
    log.info("Generador: %s · sesiones duran %d min", settings.generator_backend, settings.session_ttl_min)
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Barber AI", version=__version__, lifespan=lifespan)

# Prototipo en red local: CORS abierto
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ════════════════════ Utilidades ════════════════════
def _es_verdadero(value: str | None) -> bool:
    return (value or "").strip().lower() in {"true", "1", "si", "sí", "yes", "on"}


async def _leer_foto(upload: UploadFile | None, nombre: str, obligatoria: bool = False) -> Image.Image | None:
    if upload is None or not upload.filename:
        if obligatoria:
            raise HTTPException(400, f"Falta la foto {nombre}.")
        return None
    data = await upload.read()
    if not data:
        if obligatoria:
            raise HTTPException(400, f"La foto {nombre} está vacía.")
        return None
    if len(data) > MAX_FOTO_BYTES:
        raise HTTPException(413, f"La foto {nombre} pesa más de 25 MB.")
    try:
        return await run_in_threadpool(load_image, data)
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(400, f"La foto {nombre} no es una imagen válida.") from exc


def _imagen_base64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _decodificar_referencia(data_b64: str) -> Image.Image:
    if "," in data_b64 and data_b64.lstrip().startswith("data:"):
        data_b64 = data_b64.split(",", 1)[1]
    try:
        return load_image(base64.b64decode(data_b64, validate=False))
    except (binascii.Error, UnidentifiedImageError, OSError) as exc:
        raise HTTPException(400, "reference_base64 no es una imagen válida.") from exc


# ════════════════════ Endpoints ════════════════════
@app.get("/health")
def health():
    return {"ok": True, "generator": settings.generator_backend, "sessions": len(sessions)}


@app.get("/catalog")
def catalog():
    return list(load_catalog())


@app.post("/analyze")
async def analyze(
    frontal: UploadFile | None = File(None, description="Foto frontal (obligatoria)"),
    perfil: UploadFile | None = File(None, description="Foto de perfil (opcional)"),
    superior: UploadFile | None = File(None, description="Foto de la coronilla (opcional)"),
    hair_type: str = Form("", description="liso | ondulado | crespo"),
    style_pref: str = Form("", description="clasico | moderno | vacío"),
    consent: str = Form("false", description="Debe ser 'true'"),
):
    if not _es_verdadero(consent):
        raise HTTPException(400, "Se necesita el consentimiento del cliente (consent=true) para procesar las fotos.")
    try:
        hair = parse_hair_type(hair_type)
        style = parse_style(style_pref)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    img_frontal = await _leer_foto(frontal, "frontal", obligatoria=True)
    img_perfil = await _leer_foto(perfil, "de perfil")
    img_superior = await _leer_foto(superior, "superior")

    try:
        analyzer = await run_in_threadpool(get_analyzer)
    except FileNotFoundError as exc:
        raise HTTPException(500, str(exc)) from exc
    try:
        analysis = await run_in_threadpool(analyzer.analyze, img_frontal, img_perfil, img_superior)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    recommendations = recommend(analysis, hair, style)
    sid = sessions.create(
        {
            "frontal": img_frontal,  # solo en memoria
            "analysis": analysis,
            "recommendations": recommendations,
            "hair_type": hair,
            "style_pref": style,
        }
    )
    return {"session_id": sid, "analysis": analysis, "recommendations": recommendations}


class GenerateRequest(BaseModel):
    session_id: str
    cut_id: str
    reference_base64: str | None = None  # opcional: foto de un corte real como referencia


@app.post("/generate")
async def generate(req: GenerateRequest):
    session = sessions.get(req.session_id)
    if session is None:
        raise HTTPException(404, "La sesión no existe o ya venció. Vuelve a tomar las fotos.")
    cut = get_cut(req.cut_id)
    if cut is None:
        raise HTTPException(404, f"El corte '{req.cut_id}' no está en el catálogo.")
    reference = _decodificar_referencia(req.reference_base64) if req.reference_base64 else None

    generator = get_generator()
    inicio = time.perf_counter()
    try:
        img = await run_in_threadpool(generator.generate, session["frontal"], cut, reference)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    segundos = round(time.perf_counter() - inicio, 2)
    image_b64 = await run_in_threadpool(_imagen_base64, img)
    return {
        "cut_id": cut["id"],
        "image_base64": image_b64,
        "mime": "image/jpeg",
        "seconds": segundos,
        "backend": generator.name,
    }


@app.delete("/session/{session_id}")
def delete_session(session_id: str):
    sessions.delete(session_id)
    return {"deleted": True}
