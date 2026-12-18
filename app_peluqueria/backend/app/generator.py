"""Generadores de imagen: MockGenerator (sin GPU) y QwenGenerator (Qwen-Image-Edit-2511 en GPU)."""
from __future__ import annotations

import logging
import threading

from PIL import Image, ImageDraw, ImageFont

from .config import Settings, settings

log = logging.getLogger("barber_ai.generator")

PROMPT_TEMPLATE = (
    "Change only the hairstyle of this man to {prompt_en}. Keep exactly the same face, identity, "
    "facial features, skin tone, facial hair, expression, natural hair color, clothing, lighting, "
    "camera angle and background. Realistic photo."
)
REFERENCE_SUFFIX = " Use the hairstyle shown in the second image as reference."
NEGATIVE_PROMPT = "different person, changed face, deformed face, cartoon, blurry, extra ears"
SEED = 42


def build_prompt(cut: dict, with_reference: bool = False) -> str:
    prompt = PROMPT_TEMPLATE.format(prompt_en=cut["prompt_en"])
    return prompt + REFERENCE_SUFFIX if with_reference else prompt


def resize_for_generation(img: Image.Image, max_side: int) -> Image.Image:
    """Escala para que el lado mayor sea max_side y ambos lados sean múltiplos de 16."""
    img = img.convert("RGB")
    w, h = img.size
    escala = min(1.0, max_side / max(w, h))
    nw = max(16, int(w * escala) // 16 * 16)
    nh = max(16, int(h * escala) // 16 * 16)
    if (nw, nh) != (w, h):
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    return img


def _font(size: int) -> ImageFont.ImageFont:
    # Arial en Windows, DejaVu en Linux; si no hay, la fuente por defecto de Pillow
    for name in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


class BaseGenerator:
    name = "base"

    def generate(self, image: Image.Image, cut: dict, reference: Image.Image | None = None) -> Image.Image:
        raise NotImplementedError


# ════════════════════ Mock: prueba el flujo sin GPU ════════════════════
class MockGenerator(BaseGenerator):
    name = "mock"

    def __init__(self, cfg: Settings = settings):
        self.cfg = cfg

    def generate(self, image: Image.Image, cut: dict, reference: Image.Image | None = None) -> Image.Image:
        img = resize_for_generation(image, self.cfg.gen_max_side).copy()
        w, h = img.size
        texto = f"SIMULACIÓN (mock): {cut['nombre']}"
        size = max(14, w // 28)
        font = _font(size)
        draw = ImageDraw.Draw(img, "RGBA")
        alto_franja = int(size * 2.2)
        draw.rectangle([(0, h - alto_franja), (w, h)], fill=(0, 0, 0, 170))
        bbox = draw.textbbox((0, 0), texto, font=font)
        tx = max(8, (w - (bbox[2] - bbox[0])) // 2)
        ty = h - alto_franja + (alto_franja - (bbox[3] - bbox[1])) // 2 - bbox[1]
        draw.text((tx, ty), texto, font=font, fill=(255, 255, 255, 255))
        return img


# ════════════════════ Qwen-Image-Edit-2511 (GPU) ════════════════════
class QwenGenerator(BaseGenerator):
    """Carga perezosa del pipeline (singleton) y una sola generación a la vez."""

    name = "qwen"
    _pipe = None
    _lock = threading.Lock()

    def __init__(self, cfg: Settings = settings):
        self.cfg = cfg
        self.lightning = bool(cfg.lightning_lora_repo)

    def _load(self):
        if QwenGenerator._pipe is not None:
            return QwenGenerator._pipe

        try:
            import torch
            from diffusers import QwenImageEditPlusPipeline
            from diffusers.quantizers import PipelineQuantizationConfig
        except ImportError as exc:
            raise RuntimeError(
                "Faltan las dependencias de generación. Instala PyTorch con CUDA y luego "
                "'pip install -r requirements-gpu.txt' (README, paso 3). Detalle: " + str(exc)
            ) from exc

        if not torch.cuda.is_available():
            raise RuntimeError(
                "No se detectó una GPU NVIDIA con CUDA. Instala PyTorch con CUDA (README, paso 3) "
                "o usa GENERATOR_BACKEND=mock para probar sin GPU."
            )

        cfg = self.cfg
        kwargs: dict = {"torch_dtype": torch.bfloat16}
        if cfg.qwen_quant == "4bit":
            kwargs["quantization_config"] = PipelineQuantizationConfig(
                quant_backend="bitsandbytes_4bit",
                quant_kwargs={
                    "load_in_4bit": True,
                    "bnb_4bit_quant_type": "nf4",
                    "bnb_4bit_compute_dtype": torch.bfloat16,
                },
                components_to_quantize=["transformer", "text_encoder"],
            )
        elif cfg.qwen_quant == "8bit":
            kwargs["quantization_config"] = PipelineQuantizationConfig(
                quant_backend="bitsandbytes_8bit",
                quant_kwargs={"load_in_8bit": True},
                components_to_quantize=["transformer", "text_encoder"],
            )

        log.info("Cargando %s (cuantización: %s). La primera vez descarga el modelo...", cfg.qwen_model_id, cfg.qwen_quant)
        pipe = QwenImageEditPlusPipeline.from_pretrained(cfg.qwen_model_id, **kwargs)

        if self.lightning:
            log.info("Cargando LoRA Lightning %s / %s", cfg.lightning_lora_repo, cfg.lightning_lora_file or "(por defecto)")
            lora_kwargs = {"weight_name": cfg.lightning_lora_file} if cfg.lightning_lora_file else {}
            pipe.load_lora_weights(cfg.lightning_lora_repo, **lora_kwargs)

        if cfg.qwen_cpu_offload:
            pipe.enable_model_cpu_offload()
        else:
            pipe.to("cuda")

        QwenGenerator._pipe = pipe
        log.info("Pipeline Qwen listo.")
        return pipe

    def generate(self, image: Image.Image, cut: dict, reference: Image.Image | None = None) -> Image.Image:
        oom = None
        with QwenGenerator._lock:
            pipe = self._load()
            import torch

            img = resize_for_generation(image, self.cfg.gen_max_side)
            w, h = img.size
            images = [img]
            if reference is not None:
                images.append(resize_for_generation(reference, self.cfg.gen_max_side))

            steps = self.cfg.lightning_steps if self.lightning else self.cfg.qwen_steps
            true_cfg = 1.0 if self.lightning else self.cfg.qwen_true_cfg
            call_kwargs = dict(
                image=images,
                prompt=build_prompt(cut, with_reference=reference is not None),
                negative_prompt=NEGATIVE_PROMPT,
                true_cfg_scale=true_cfg,
                num_inference_steps=steps,
                height=h,
                width=w,
                num_images_per_prompt=1,
                generator=torch.Generator(device="cpu").manual_seed(SEED),
            )
            if self.cfg.qwen_guidance_scale is not None:
                call_kwargs["guidance_scale"] = self.cfg.qwen_guidance_scale

            try:
                with torch.inference_mode():
                    result = pipe(**call_kwargs).images[0]
            except torch.cuda.OutOfMemoryError as exc:
                oom = exc
            finally:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

        if oom is not None:
            raise RuntimeError(
                "La GPU se quedó sin memoria (CUDA out of memory). Usa QWEN_QUANT=4bit, "
                "QWEN_CPU_OFFLOAD=1 y baja GEN_MAX_SIDE a 768."
            ) from oom
        return result


# ════════════════════ Fábrica ════════════════════
_generator: BaseGenerator | None = None
_generator_lock = threading.Lock()


def get_generator(cfg: Settings = settings) -> BaseGenerator:
    """Generador único según GENERATOR_BACKEND (mock | qwen)."""
    global _generator
    with _generator_lock:
        if _generator is None:
            _generator = QwenGenerator(cfg) if cfg.generator_backend == "qwen" else MockGenerator(cfg)
        return _generator

