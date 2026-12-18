"""Configuración leída del archivo .env (o de variables de entorno)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BACKEND_DIR / "models"
CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"

# Las variables que ya existan en el entorno tienen prioridad sobre el .env
load_dotenv(BACKEND_DIR / ".env", override=False)


def _str(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    # Permite comentarios al final de la línea: QWEN_QUANT=4bit  # comentario
    return value.split("#", 1)[0].strip()


def _int(name: str, default: int) -> int:
    raw = _str(name)
    try:
        return int(raw) if raw else default
    except ValueError as exc:
        raise ValueError(f"{name} debe ser un número entero (valor actual: {raw!r})") from exc


def _float(name: str, default: float | None) -> float | None:
    raw = _str(name)
    try:
        return float(raw) if raw else default
    except ValueError as exc:
        raise ValueError(f"{name} debe ser un número (valor actual: {raw!r})") from exc


def _bool(name: str, default: bool) -> bool:
    raw = _str(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "si", "sí", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    generator_backend: str
    qwen_model_id: str
    qwen_quant: str
    qwen_steps: int
    qwen_true_cfg: float
    qwen_guidance_scale: float | None
    qwen_cpu_offload: bool
    gen_max_side: int
    lightning_lora_repo: str
    lightning_lora_file: str
    lightning_steps: int
    session_ttl_min: int


def load_settings() -> Settings:
    backend = _str("GENERATOR_BACKEND", "mock").lower()
    if backend not in {"mock", "qwen"}:
        raise ValueError(f"GENERATOR_BACKEND debe ser 'mock' o 'qwen' (valor actual: {backend!r})")

    quant = _str("QWEN_QUANT", "4bit").lower()
    if quant not in {"4bit", "8bit", "none"}:
        raise ValueError(f"QWEN_QUANT debe ser '4bit', '8bit' o 'none' (valor actual: {quant!r})")

    max_side = _int("GEN_MAX_SIDE", 1024)
    max_side = max(256, max_side - max_side % 16)  # múltiplo de 16

    return Settings(
        generator_backend=backend,
        qwen_model_id=_str("QWEN_MODEL_ID", "Qwen/Qwen-Image-Edit-2511"),
        qwen_quant=quant,
        qwen_steps=_int("QWEN_STEPS", 30),
        qwen_true_cfg=_float("QWEN_TRUE_CFG", 4.0),
        qwen_guidance_scale=_float("QWEN_GUIDANCE_SCALE", None),
        qwen_cpu_offload=_bool("QWEN_CPU_OFFLOAD", True),
        gen_max_side=max_side,
        lightning_lora_repo=_str("LIGHTNING_LORA_REPO"),
        lightning_lora_file=_str("LIGHTNING_LORA_FILE"),
        lightning_steps=_int("LIGHTNING_STEPS", 8),
        session_ttl_min=max(1, _int("SESSION_TTL_MIN", 30)),
    )


settings = load_settings()
