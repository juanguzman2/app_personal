"""Análisis facial: puntos de la cara -> métricas -> forma del rostro, frente y densidad de pelo.

Usa la API *Tasks* de MediaPipe:
- FaceLandmarker (478 puntos) para medir el rostro.
- ImageSegmenter con hair_segmenter.tflite para la máscara de pelo.
"""
from __future__ import annotations

import atexit
import io
import threading
from pathlib import Path
from typing import BinaryIO, Union

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from PIL import Image, ImageOps

from .config import MODELS_DIR

ImageSource = Union[Image.Image, bytes, bytearray, str, Path, BinaryIO]

# ════════════════════ Índices de la malla facial ════════════════════
P_FRENTE = 10          # parte alta de la frente
P_MENTON = 152         # mentón
P_POMULOS = (234, 454)  # ancho máximo
P_SIENES = (54, 284)   # ancho de frente
P_MANDIBULA = (172, 397)
P_CERCA_MENTON = (150, 379)
P_NARIZ = 1

FORMAS = ("ovalado", "redondo", "cuadrado", "alargado", "corazon", "diamante")
FORMA_ETIQUETA = {
    "ovalado": "Ovalado",
    "redondo": "Redondo",
    "cuadrado": "Cuadrado",
    "alargado": "Alargado",
    "corazon": "Corazón",
    "diamante": "Diamante",
}

# Umbrales (calibrar con fotos reales: ver sección 7 del README)
UMBRAL_GIRO = 0.12
UMBRAL_FRENTE_AMPLIA = 0.22
UMBRAL_DENSIDAD_ALTA = 0.22
UMBRAL_DENSIDAD_MEDIA = 0.10
BANDA_FRENTE_PX = 5

# Las fotos de celular son grandes; con este tamaño los puntos siguen siendo precisos
MAX_LADO_ANALISIS = 2048


def load_image(src: ImageSource, max_side: int | None = MAX_LADO_ANALISIS) -> Image.Image:
    """Abre una imagen corrigiendo la rotación EXIF (las fotos de celular vienen rotadas)."""
    if isinstance(src, Image.Image):
        img = src
    elif isinstance(src, (bytes, bytearray)):
        img = Image.open(io.BytesIO(src))
    else:
        img = Image.open(src)
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:  # EXIF corrupto: seguimos con la imagen tal cual
        pass
    img = img.convert("RGB")
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return img


def _mp_image(img: Image.Image) -> mp.Image:
    data = np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=data)


def classify(m: dict[str, float]) -> str:
    """Clasificación heurística de la forma del rostro (en este orden).

    Para calibrar: reemplaza esta función por un modelo entrenado (README, sección 7).
    """
    if m["largo_ancho"] >= 1.42:
        return "alargado"
    if m["frente_pomulos"] > m["mandibula_pomulos"] + 0.08 and m["menton_mandibula"] < 0.60:
        return "corazon"
    if m["frente_pomulos"] < 0.85 and m["mandibula_pomulos"] < 0.85:
        return "diamante"
    if m["largo_ancho"] < 1.20:
        return "redondo"
    if m["mandibula_pomulos"] >= 0.88 and m["menton_mandibula"] >= 0.62:
        return "cuadrado"
    return "ovalado"


def nivel_densidad(fraccion: float) -> str:
    if fraccion > UMBRAL_DENSIDAD_ALTA:
        return "alta"
    if fraccion > UMBRAL_DENSIDAD_MEDIA:
        return "media"
    return "baja"


class FaceAnalyzer:
    """Carga los modelos una vez y analiza fotos. Es seguro llamarlo desde varios hilos."""

    def __init__(self, models_dir: Path | str = MODELS_DIR):
        models_dir = Path(models_dir)
        face_path = models_dir / "face_landmarker.task"
        hair_path = models_dir / "hair_segmenter.tflite"
        faltan = [p.name for p in (face_path, hair_path) if not p.exists()]
        if faltan:
            raise FileNotFoundError(
                f"Faltan los modelos de MediaPipe ({', '.join(faltan)}) en {models_dir}. "
                "Ejecuta: python scripts/download_models.py"
            )

        # model_asset_buffer evita problemas con rutas de Windows que tienen tildes o espacios
        self._landmarker = vision.FaceLandmarker.create_from_options(
            vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_buffer=face_path.read_bytes()),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
            )
        )
        self._segmenter = vision.ImageSegmenter.create_from_options(
            vision.ImageSegmenterOptions(
                base_options=BaseOptions(model_asset_buffer=hair_path.read_bytes()),
                running_mode=vision.RunningMode.IMAGE,
                output_category_mask=True,
                output_confidence_masks=False,
            )
        )
        # Las tareas de MediaPipe no son seguras entre hilos: una llamada a la vez
        self._lock = threading.Lock()
        atexit.register(self.close)

    def close(self) -> None:
        for task in (getattr(self, "_landmarker", None), getattr(self, "_segmenter", None)):
            try:
                if task is not None:
                    task.close()
            except Exception:
                pass
        self._landmarker = self._segmenter = None

    # ──────────────────── Modelos ────────────────────
    def landmarks(self, img: Image.Image) -> np.ndarray | None:
        """Devuelve los 478 puntos en píxeles (x, y) o None si no hay rostro."""
        with self._lock:
            result = self._landmarker.detect(_mp_image(img))
        if not result.face_landmarks:
            return None
        w, h = img.size
        return np.array([[p.x * w, p.y * h] for p in result.face_landmarks[0]], dtype=np.float64)

    def hair_mask(self, img: Image.Image) -> np.ndarray:
        """Máscara booleana (alto x ancho) con True donde hay pelo."""
        with self._lock:
            result = self._segmenter.segment(_mp_image(img))
        mask = result.category_mask.numpy_view()
        if mask.ndim == 3:
            mask = mask[..., 0]
        return mask == 1  # etiquetas del modelo: 0 = fondo, 1 = pelo

    # ──────────────────── Análisis completo ────────────────────
    def analyze(
        self,
        frontal: ImageSource,
        perfil: ImageSource | None = None,
        superior: ImageSource | None = None,
    ) -> dict:
        front = load_image(frontal)
        pts = self.landmarks(front)
        if pts is None:
            raise ValueError(
                "No se detectó un rostro en la foto frontal. Usa más luz, que el cliente mire de frente, "
                "sin gorra, y que la cara ocupe al menos un tercio de la foto."
            )

        def d(a: int, b: int) -> float:
            return float(np.linalg.norm(pts[a] - pts[b]))

        largo = d(P_FRENTE, P_MENTON)
        ancho = d(*P_POMULOS)
        if ancho < 1 or largo < 1:
            raise ValueError("El rostro detectado es demasiado pequeño. Acerca la cámara al cliente.")
        mandibula = d(*P_MANDIBULA)

        metrics = {
            "largo_ancho": largo / ancho,
            "frente_pomulos": d(*P_SIENES) / ancho,
            "mandibula_pomulos": mandibula / ancho,
            "menton_mandibula": d(*P_CERCA_MENTON) / mandibula if mandibula > 0 else 0.0,
        }
        forma = classify(metrics)

        avisos: list[str] = []
        asimetria = abs(d(P_NARIZ, P_POMULOS[0]) - d(P_NARIZ, P_POMULOS[1])) / ancho
        if asimetria > UMBRAL_GIRO:
            avisos.append(
                "La cara parece girada: pide al cliente que mire de frente a la cámara "
                "para que la forma del rostro sea más precisa."
            )

        # ── Frente / entradas (con la máscara de pelo de la foto frontal) ──
        mask_front = self.hair_mask(front)
        frente_alta = self._frente_alta(mask_front, pts, largo)
        frente = "amplia" if frente_alta is None or frente_alta > UMBRAL_FRENTE_AMPLIA else "normal"

        # ── Densidad: fracción de pelo en la mitad superior de cada foto ──
        fracciones = {"frontal": self._fraccion_pelo(mask_front)}
        for nombre, src in (("perfil", perfil), ("superior", superior)):
            if src is not None:
                fracciones[nombre] = self._fraccion_pelo(self.hair_mask(load_image(src)))
        densidad_valor = float(np.mean(list(fracciones.values())))
        densidad = nivel_densidad(densidad_valor)
        if len(fracciones) < 3:
            faltantes = [n for n in ("perfil", "superior") if n not in fracciones]
            avisos.append(
                f"Sin foto {' ni '.join(faltantes)}: la densidad del pelo se estimó con menos información."
            )

        return {
            "face_shape": forma,
            "face_shape_label": FORMA_ETIQUETA[forma],
            "frente": frente,
            "densidad": densidad,
            "metrics": {
                **{k: round(v, 3) for k, v in metrics.items()},
                "asimetria": round(asimetria, 3),
                "frente_alta": None if frente_alta is None else round(frente_alta, 3),
                "densidad_pelo": round(densidad_valor, 3),
                "densidad_por_foto": {k: round(v, 3) for k, v in fracciones.items()},
            },
            "avisos": avisos,
            "fotos": list(fracciones.keys()),
        }

    @staticmethod
    def _frente_alta(mask: np.ndarray, pts: np.ndarray, largo: float) -> float | None:
        """Distancia del punto 10 al borde del pelo, normalizada por el largo del rostro.

        Busca hacia arriba desde el punto 10, en una banda central de 5 px, la primera fila
        con pelo (la línea del nacimiento del pelo). Devuelve None si no hay pelo encima.
        """
        h, w = mask.shape
        x10 = int(round(pts[P_FRENTE][0]))
        y10 = int(round(pts[P_FRENTE][1]))
        y10 = min(max(y10, 0), h - 1)
        mitad = BANDA_FRENTE_PX // 2
        x0, x1 = max(0, x10 - mitad), min(w, x10 + mitad + 1)
        if x0 >= x1:
            return None
        filas_con_pelo = np.flatnonzero(mask[: y10 + 1, x0:x1].any(axis=1))
        if filas_con_pelo.size == 0:
            return None
        y_pelo = int(filas_con_pelo[-1])  # la más cercana al punto 10
        return (y10 - y_pelo) / largo

    @staticmethod
    def _fraccion_pelo(mask: np.ndarray) -> float:
        mitad_superior = mask[: max(1, mask.shape[0] // 2)]
        return float(mitad_superior.mean())


_analyzer: FaceAnalyzer | None = None
_analyzer_lock = threading.Lock()


def get_analyzer() -> FaceAnalyzer:
    """Instancia única (los modelos se cargan una sola vez)."""
    global _analyzer
    with _analyzer_lock:
        if _analyzer is None:
            _analyzer = FaceAnalyzer()
        return _analyzer
