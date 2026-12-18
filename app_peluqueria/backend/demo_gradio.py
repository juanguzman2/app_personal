"""Demo web para probar Barber AI en el PC, sin la app y sin pasar por HTTP.

Uso (desde la carpeta backend):  python demo_gradio.py   ->  http://127.0.0.1:7860
"""
from __future__ import annotations

import time

import gradio as gr

from app.config import settings
from app.face_analysis import get_analyzer, load_image
from app.generator import get_generator
from app.recommender import get_cut, recommend

METRICAS = [
    ("largo_ancho", "Largo / ancho", "≥ 1.42 alargado · < 1.20 redondo"),
    ("frente_pomulos", "Frente / pómulos", "Ancho de sienes vs. pómulos"),
    ("mandibula_pomulos", "Mandíbula / pómulos", "≥ 0.88 mandíbula marcada"),
    ("menton_mandibula", "Mentón / mandíbula", "< 0.60 mentón fino"),
    ("asimetria", "Asimetría (giro)", "> 0.12 cara girada"),
    ("frente_alta", "Frente alta", "> 0.22 frente amplia (vacío = sin pelo encima)"),
    ("densidad_pelo", "Densidad de pelo", "> 0.22 alta · > 0.10 media"),
]


def analizar(frontal, perfil, superior, hair_type, style_pref):
    if not frontal:
        raise gr.Error("Sube la foto frontal (es obligatoria).")
    try:
        analysis = get_analyzer().analyze(frontal, perfil or None, superior or None)
    except FileNotFoundError as exc:
        raise gr.Error(str(exc))
    except ValueError as exc:
        raise gr.Error(str(exc))

    recs = recommend(analysis, hair_type, style_pref)
    m = analysis["metrics"]
    tabla = [[nombre, "—" if m.get(k) is None else m[k], ayuda] for k, nombre, ayuda in METRICAS]

    resumen = (
        f"## Rostro **{analysis['face_shape_label']}**\n"
        f"Frente **{analysis['frente']}** · densidad **{analysis['densidad']}** · "
        f"fotos usadas: {', '.join(analysis['fotos'])}"
    )
    avisos = "\n".join(f"⚠️ {a}" for a in analysis["avisos"]) or "Sin avisos."

    bloques = []
    for i, r in enumerate(recs, 1):
        razones = "\n".join(f"  - {x}" for x in r["razones"])
        bloques.append(f"### {i}. {r['nombre']}  ·  puntaje {r['score']}\n{r['descripcion']}\n\n{razones}")
    recomendaciones = "\n\n".join(bloques) or "Ningún corte del catálogo aplica a este tipo de pelo."

    estado = {"frontal": load_image(frontal), "recs": recs}
    botones = [
        gr.update(value=f"Generar {i + 1}: {recs[i]['nombre']}", interactive=True)
        if i < len(recs)
        else gr.update(value=f"Generar corte {i + 1}", interactive=False)
        for i in range(3)
    ]
    return (resumen, tabla, avisos, recomendaciones, estado, *botones)


def generar(indice, estado, referencia):
    if not estado or indice >= len(estado.get("recs", [])):
        raise gr.Error("Primero presiona «Analizar».")
    rec = estado["recs"][indice]
    cut = get_cut(rec["id"])
    ref = load_image(referencia) if referencia else None
    generador = get_generator()
    inicio = time.perf_counter()
    try:
        img = generador.generate(estado["frontal"], cut, ref)
    except RuntimeError as exc:
        raise gr.Error(str(exc))
    segundos = time.perf_counter() - inicio
    return img, f"**{rec['nombre']}** · {segundos:.1f} s · generador `{generador.name}` · *Simulación*"


with gr.Blocks(title="Barber AI · demo") as demo:
    gr.Markdown(
        "# Barber AI · recomendador de cortes\n"
        f"Generador actual: **{settings.generator_backend}**"
        + (" (simulación sin GPU: cambia `GENERATOR_BACKEND=qwen` en `.env` para usar la GPU)"
           if settings.generator_backend == "mock" else "")
    )
    estado = gr.State()

    with gr.Row():
        foto_frontal = gr.Image(label="Frontal (obligatoria)", type="filepath", sources=["upload", "webcam"])
        foto_perfil = gr.Image(label="Perfil (opcional)", type="filepath", sources=["upload", "webcam"])
        foto_superior = gr.Image(label="Superior / coronilla (opcional)", type="filepath", sources=["upload", "webcam"])

    with gr.Row():
        tipo_pelo = gr.Radio(
            [("Liso", "liso"), ("Ondulado", "ondulado"), ("Crespo", "crespo")],
            value="liso",
            label="Tipo de pelo",
        )
        estilo = gr.Radio(
            [("Sin preferencia", ""), ("Clásico", "clasico"), ("Moderno", "moderno")],
            value="",
            label="Estilo preferido",
        )
    btn_analizar = gr.Button("Analizar", variant="primary")

    with gr.Row():
        with gr.Column():
            out_resumen = gr.Markdown()
            out_tabla = gr.Dataframe(headers=["Métrica", "Valor", "Referencia"], interactive=False, wrap=True)
            out_avisos = gr.Markdown()
        with gr.Column():
            out_recs = gr.Markdown()

    gr.Markdown("### Ver cómo le queda")
    referencia = gr.Image(label="Referencia del corte (opcional: un trabajo real tuyo)", type="filepath", height=200)
    with gr.Row():
        btn_gen = [gr.Button(f"Generar corte {i + 1}", interactive=False) for i in range(3)]
    out_img = gr.Image(label="Resultado (simulación)", type="pil", interactive=False, height=560)
    out_info = gr.Markdown()

    btn_analizar.click(
        analizar,
        inputs=[foto_frontal, foto_perfil, foto_superior, tipo_pelo, estilo],
        outputs=[out_resumen, out_tabla, out_avisos, out_recs, estado, *btn_gen],
    )
    for i, btn in enumerate(btn_gen):
        btn.click(lambda e, r, i=i: generar(i, e, r), inputs=[estado, referencia], outputs=[out_img, out_info])


if __name__ == "__main__":
    # Una generación a la vez: la GPU no aguanta dos en paralelo
    demo.queue(default_concurrency_limit=1).launch(server_name="127.0.0.1", server_port=7860)
