"""Pruebas del backend (modo mock, sin GPU).

Correr desde la carpeta backend:  python -m pytest -q
Para probar el flujo completo con una foto real:  set BARBER_TEST_FACE=C:\\ruta\\selfie.jpg
"""
from __future__ import annotations

import base64
import io
import os
import sys
from pathlib import Path

import pytest
from PIL import Image

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
os.environ["GENERATOR_BACKEND"] = "mock"  # nunca usar la GPU en las pruebas

from app.config import MODELS_DIR, settings  # noqa: E402
from app.face_analysis import classify  # noqa: E402
from app.generator import MockGenerator, build_prompt, resize_for_generation  # noqa: E402
from app.recommender import load_catalog, parse_style, recommend  # noqa: E402

HAY_MODELOS = (MODELS_DIR / "face_landmarker.task").exists() and (MODELS_DIR / "hair_segmenter.tflite").exists()
FOTO_REAL = os.getenv("BARBER_TEST_FACE")


def _jpeg(color=(200, 180, 160), size=(640, 800)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


def _analisis(forma="ovalado", densidad="media", frente="normal") -> dict:
    return {"face_shape": forma, "densidad": densidad, "frente": frente}


# ════════════════════ Catálogo y recomendador ════════════════════
def test_catalogo_tiene_12_cortes_validos():
    cat = load_catalog()
    assert len(cat) == 12
    ids = {c["id"] for c in cat}
    assert len(ids) == 12
    for c in cat:
        assert set(c["rostros"]) == {"ovalado", "redondo", "cuadrado", "alargado", "corazon", "diamante"}
        assert c["densidad_min"] in {"baja", "media", "alta"}
        assert c["estilo"] in {"clasico", "moderno"}
        assert set(c["tipos_pelo"]) <= {"liso", "ondulado", "crespo"}
        assert c["prompt_en"]


def test_filtro_duro_por_tipo_de_pelo():
    for rec in recommend(_analisis(), "crespo"):
        cut = next(c for c in load_catalog() if c["id"] == rec["id"])
        assert "crespo" in cut["tipos_pelo"]


def test_devuelve_top3_ordenado_con_razones():
    recs = recommend(_analisis("redondo"), "liso", "moderno")
    assert len(recs) == 3
    assert [r["score"] for r in recs] == sorted((r["score"] for r in recs), reverse=True)
    assert all(r["razones"] and isinstance(r["razones"][0], str) for r in recs)
    assert recs[0]["razones"][0] == "Favorece mucho el rostro redondo"


def test_reglas_de_puntaje():
    low_fade = {"id": "low_fade_texturizado"}
    base = {r["id"]: r["score"] for r in recommend(_analisis("redondo", "media"), "liso", top_n=12)}
    # rostros["redondo"] = 3 -> 6 puntos
    assert base[low_fade["id"]] == 6
    # densidad menor que densidad_min (media) -> -3
    baja = {r["id"]: r["score"] for r in recommend(_analisis("redondo", "baja"), "liso", top_n=12)}
    assert baja[low_fade["id"]] == 3
    # densidad baja + bueno_poca_densidad -> +2 (buzz: redondo -1 -> -2 + 2 = 0)
    assert baja["buzz_cut"] == 0
    # frente amplia + cubre_entradas -> +2 (french crop: redondo 1 -> 2 + 2 = 4)
    amplia = {r["id"]: r["score"] for r in recommend(_analisis("redondo", "media", "amplia"), "liso", top_n=12)}
    assert amplia["mid_fade_french_crop"] == 4
    # estilo preferido -> +1
    estilo = {r["id"]: r["score"] for r in recommend(_analisis("redondo", "media"), "liso", "moderno", top_n=12)}
    assert estilo[low_fade["id"]] == 7


def test_estilo_acepta_tildes_y_vacio():
    assert parse_style("Clásico") == "clasico"
    assert parse_style("") is None
    with pytest.raises(ValueError):
        parse_style("punk")


def test_clasificacion_en_orden():
    assert classify({"largo_ancho": 1.5, "frente_pomulos": 0.9, "mandibula_pomulos": 0.9, "menton_mandibula": 0.7}) == "alargado"
    assert classify({"largo_ancho": 1.3, "frente_pomulos": 0.95, "mandibula_pomulos": 0.8, "menton_mandibula": 0.5}) == "corazon"
    assert classify({"largo_ancho": 1.3, "frente_pomulos": 0.8, "mandibula_pomulos": 0.8, "menton_mandibula": 0.7}) == "diamante"
    assert classify({"largo_ancho": 1.1, "frente_pomulos": 0.9, "mandibula_pomulos": 0.9, "menton_mandibula": 0.7}) == "redondo"
    assert classify({"largo_ancho": 1.3, "frente_pomulos": 0.9, "mandibula_pomulos": 0.9, "menton_mandibula": 0.7}) == "cuadrado"
    assert classify({"largo_ancho": 1.3, "frente_pomulos": 0.9, "mandibula_pomulos": 0.86, "menton_mandibula": 0.7}) == "ovalado"


# ════════════════════ Generador ════════════════════
def test_resize_multiplo_de_16():
    img = resize_for_generation(Image.new("RGB", (3024, 4032)), 1024)
    assert img.size[0] % 16 == 0 and img.size[1] % 16 == 0
    assert max(img.size) <= 1024


def test_mock_generator_dibuja_franja():
    cut = load_catalog()[0]
    img = MockGenerator().generate(Image.new("RGB", (900, 1200), (90, 90, 90)), cut)
    assert max(img.size) <= settings.gen_max_side
    assert img.getpixel((img.size[0] // 2, img.size[1] - 2)) != (90, 90, 90)  # hay franja abajo


def test_prompt_con_y_sin_referencia():
    cut = load_catalog()[0]
    assert cut["prompt_en"] in build_prompt(cut)
    assert build_prompt(cut, with_reference=True).endswith("as reference.")


# ════════════════════ API ════════════════════
@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


def test_health_y_catalogo(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True and r.json()["generator"] == "mock"
    assert len(client.get("/catalog").json()) == 12


def test_analyze_sin_consentimiento_da_400(client):
    r = client.post("/analyze", files={"frontal": ("f.jpg", _jpeg(), "image/jpeg")}, data={"hair_type": "liso"})
    assert r.status_code == 400
    assert "consentimiento" in r.json()["detail"]


def test_analyze_tipo_de_pelo_invalido_da_422(client):
    r = client.post(
        "/analyze",
        files={"frontal": ("f.jpg", _jpeg(), "image/jpeg")},
        data={"hair_type": "verde", "consent": "true"},
    )
    assert r.status_code == 422


def test_analyze_sin_frontal_da_400(client):
    r = client.post("/analyze", data={"hair_type": "liso", "consent": "true"})
    assert r.status_code == 400


@pytest.mark.skipif(not HAY_MODELOS, reason="Faltan los modelos: python scripts/download_models.py")
def test_analyze_sin_rostro_da_422(client):
    r = client.post(
        "/analyze",
        files={"frontal": ("f.jpg", _jpeg(), "image/jpeg")},
        data={"hair_type": "liso", "consent": "true"},
    )
    assert r.status_code == 422
    assert "No se detectó un rostro" in r.json()["detail"]


def test_generate_sesion_inexistente_da_404(client):
    r = client.post("/generate", json={"session_id": "no-existe", "cut_id": "buzz_cut"})
    assert r.status_code == 404


def test_delete_session(client):
    assert client.delete("/session/cualquiera").json() == {"deleted": True}


@pytest.mark.skipif(not (HAY_MODELOS and FOTO_REAL), reason="Define BARBER_TEST_FACE con una foto frontal real")
def test_flujo_completo_con_foto_real(client):
    foto = Path(FOTO_REAL).read_bytes()
    r = client.post(
        "/analyze",
        files={"frontal": ("f.jpg", foto, "image/jpeg"), "perfil": ("p.jpg", foto, "image/jpeg")},
        data={"hair_type": "liso", "style_pref": "moderno", "consent": "true"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["analysis"]["face_shape"] in {"ovalado", "redondo", "cuadrado", "alargado", "corazon", "diamante"}
    assert len(body["recommendations"]) == 3
    sid = body["session_id"]

    g = client.post("/generate", json={"session_id": sid, "cut_id": body["recommendations"][0]["id"]})
    assert g.status_code == 200, g.text
    data = g.json()
    assert data["backend"] == "mock" and data["seconds"] >= 0
    Image.open(io.BytesIO(base64.b64decode(data["image_base64"]))).verify()

    assert client.delete(f"/session/{sid}").json() == {"deleted": True}
    assert client.post("/generate", json={"session_id": sid, "cut_id": "buzz_cut"}).status_code == 404
