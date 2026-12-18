"""Descarga los modelos de MediaPipe a backend/models/.

Uso (desde la carpeta backend):  python scripts/download_models.py
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"

MODELOS = {
    "face_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"
    ),
    "hair_segmenter.tflite": (
        "https://storage.googleapis.com/mediapipe-models/image_segmenter/hair_segmenter/float32/latest/hair_segmenter.tflite"
    ),
}


def descargar(nombre: str, url: str, forzar: bool = False) -> None:
    destino = MODELS_DIR / nombre
    if destino.exists() and destino.stat().st_size > 0 and not forzar:
        print(f"[ok] {nombre} ya existe ({destino.stat().st_size / 1e6:.1f} MB)")
        return
    print(f"[..] Descargando {nombre}...")
    temporal = destino.with_suffix(destino.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as resp, open(temporal, "wb") as out:
        while chunk := resp.read(1 << 16):
            out.write(chunk)
    temporal.replace(destino)
    print(f"[ok] {nombre} listo ({destino.stat().st_size / 1e6:.1f} MB)")


def main() -> int:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    forzar = "--force" in sys.argv
    try:
        for nombre, url in MODELOS.items():
            descargar(nombre, url, forzar)
    except Exception as exc:  # noqa: BLE001
        print(f"[error] Error descargando los modelos: {exc}", file=sys.stderr)
        return 1
    print(f"Modelos en {MODELS_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
