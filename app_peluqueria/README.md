# Barber AI: recomendador de cortes con IA

App para barberías: el barbero toma **3 fotos** al cliente (frontal, perfil y superior). La app analiza el rostro y el cabello, **recomienda los 3 mejores cortes** y genera una **imagen con IA** de cómo se vería el cliente con cada uno. La generación corre **localmente en la GPU** del PC con un modelo abierto.

> Este README describe cómo funciona el proyecto y sirve como guía de instalación.

### Estado

| Parte | Estado |
|---|---|
| Análisis facial (MediaPipe) | Funciona y está probado con fotos reales. **Faltan calibrar los umbrales** (sección 7). |
| Recomendador + catálogo de 12 cortes | Funciona y tiene pruebas automáticas (`python -m pytest -q`). |
| API (FastAPI) y demo (Gradio) | Funcionan y están probadas en modo `mock`. |
| App móvil (Expo SDK 58) | Probada de punta a punta en su versión web (cámara, análisis, simulación, nuevo cliente). Falta probarla en un celular real con Expo Go. |
| Generación con Qwen en GPU | Programada según la API de `diffusers` 0.43, pero **sin probar**: el entorno donde se construyó no tenía GPU. |

---

## 1. Arquitectura

```
┌──────────────────────┐   HTTP (LAN)   ┌──────────────────────────────────────────┐
│ App móvil (Expo/RN)  │ ─────────────▶ │ Backend (FastAPI, Python)                │
│ - Captura guiada x3  │                │ 1. Análisis facial (MediaPipe, CPU)      │
│ - Datos del barbero  │ ◀───────────── │ 2. Recomendador por reglas (catálogo)    │
│ - Resultados + IA    │   JSON + img   │ 3. Generador (Qwen-Image-Edit, GPU)      │
└──────────────────────┘                └──────────────────────────────────────────┘
                                         + demo web en Gradio para probar sin la app
```

| Pieza | Tecnología | Licencia |
|---|---|---|
| Puntos faciales (478) | MediaPipe Face Landmarker (`.task`) | Apache 2.0 |
| Segmentación de pelo | MediaPipe Hair Segmenter (`.tflite`) | Apache 2.0 |
| Edición generativa | **Qwen-Image-Edit-2511** vía `diffusers` (`QwenImageEditPlusPipeline`) | Apache 2.0 (uso comercial permitido) |
| Alternativa rápida | HairFastGAN (transferencia de peinado desde una foto de referencia) | MIT |
| API | FastAPI + Uvicorn | — |
| Demo | Gradio | — |
| App | Expo (React Native, TypeScript) + `expo-camera` | — |

**No usar FLUX.1 Kontext [dev] en producción:** tiene licencia no comercial.

---

## 2. Estructura del proyecto

```
app_peluqueria/
├── README.md
├── backend/
│   ├── .env.example
│   ├── requirements.txt          # base (sin GPU)
│   ├── requirements-gpu.txt      # diffusers, transformers, bitsandbytes...
│   ├── demo_gradio.py            # demo web para probar en el PC
│   ├── scripts/
│   │   └── download_models.py    # descarga los modelos de MediaPipe a models/
│   ├── models/                   # face_landmarker.task, hair_segmenter.tflite (no se suben a git)
│   ├── tests/
│   │   └── test_backend.py       # pruebas en modo mock: python -m pytest -q
│   └── app/
│       ├── __init__.py
│       ├── config.py             # lee .env
│       ├── face_analysis.py      # landmarks -> métricas -> forma del rostro
│       ├── recommender.py        # reglas + puntaje
│       ├── catalog.json          # catálogo de cortes con etiquetas y prompt
│       ├── generator.py          # MockGenerator / QwenGenerator
│       └── main.py               # FastAPI
└── mobile/                       # app Expo (SDK 58, TypeScript)
    ├── App.tsx                   # flujo: consentimiento → captura → barbero → resultados
    ├── app.json                  # nombre, tema oscuro y permiso de cámara
    └── src/
        ├── config.ts             # API_URL = http://<IP-del-PC>:8000
        ├── api.ts                # llamadas a la API (con timeout largo)
        ├── ui.tsx                # paleta, Button, Chip, Notice
        ├── components/
        │   └── Silhouette.tsx    # siluetas guía sobre la cámara (SVG)
        └── screens/
            ├── ConsentScreen.tsx
            ├── CaptureScreen.tsx
            ├── BarberInputScreen.tsx
            └── ResultsScreen.tsx
```

---

## 3. Especificación del backend

### 3.1 Configuración (`.env`)

```ini
GENERATOR_BACKEND=mock          # mock = sin GPU (prueba el flujo) | qwen = genera con GPU
QWEN_MODEL_ID=Qwen/Qwen-Image-Edit-2511
QWEN_QUANT=4bit                 # 4bit (12-16 GB VRAM) | 8bit (24 GB) | none (48 GB+)
QWEN_STEPS=30
QWEN_TRUE_CFG=4.0
QWEN_GUIDANCE_SCALE=            # opcional; vacío = no se envía (Qwen-Image-Edit usa true_cfg_scale)
QWEN_CPU_OFFLOAD=1              # pasa partes del modelo a la RAM: más lento, pero cabe en menos VRAM
GEN_MAX_SIDE=1024               # lado mayor de la imagen que entra al generador (múltiplo de 16)
LIGHTNING_LORA_REPO=            # opcional: LoRA Lightning para generar en ~8 pasos
LIGHTNING_LORA_FILE=
LIGHTNING_STEPS=8               # pasos con Lightning (usa los que indique el LoRA: suelen ser 4 u 8)
SESSION_TTL_MIN=30              # las fotos se borran solas de la memoria
```

### 3.2 Análisis facial (`face_analysis.py`)

- Cargar imágenes con `PIL.ImageOps.exif_transpose`, porque las fotos de celular vienen rotadas.
- Usar la API **Tasks** de MediaPipe (`mediapipe.tasks.python.vision.FaceLandmarker` e `ImageSegmenter`), no la API legacy `mp.solutions`.
- Índices de la malla facial:

| Medida | Puntos |
|---|---|
| Parte alta de la frente | 10 |
| Mentón | 152 |
| Pómulos (ancho máximo) | 234 – 454 |
| Sienes (ancho de frente) | 54 – 284 |
| Ángulo de mandíbula | 172 – 397 |
| Cerca del mentón | 150 – 379 |
| Nariz (simetría) | 1 |

- Métricas:
  - `largo_ancho = d(10,152) / d(234,454)`
  - `frente_pomulos = d(54,284) / d(234,454)`
  - `mandibula_pomulos = d(172,397) / d(234,454)`
  - `menton_mandibula = d(150,379) / d(172,397)`
- Clasificación heurística, evaluada en este orden (**hay que calibrar los umbrales con fotos reales**):
  1. `largo_ancho >= 1.42` → **alargado**
  2. `frente_pomulos > mandibula_pomulos + 0.08` y `menton_mandibula < 0.60` → **corazón**
  3. `frente_pomulos < 0.85` y `mandibula_pomulos < 0.85` → **diamante**
  4. `largo_ancho < 1.20` → **redondo**
  5. `mandibula_pomulos >= 0.88` y `menton_mandibula >= 0.62` → **cuadrado**
  6. si no cumple nada → **ovalado**
- **Advertencia de cara girada:** si `|d(1,234) − d(1,454)| / d(234,454) > 0.12`, devolver un aviso.
- **Frente o entradas** (con la máscara de pelo de la foto frontal): busca hacia arriba desde el punto 10, en una banda central de 5 px, la última fila con pelo. Calcula `frente_alta = (y_10 − y_pelo) / largo_rostro`. Si da `> 0.22`, la frente es **amplia**. Si no hay pelo encima, también es amplia.
- **Densidad** (aproximación simple usando frontal, perfil y superior): toma la fracción de píxeles de pelo en la mitad superior de cada foto y promedia. Más de 0.22 es **alta**, más de 0.10 es **media** y el resto es **baja**. Más adelante se reemplaza por un clasificador entrenado.
- Si no se detecta un rostro en la foto frontal, lanzar `ValueError` con un mensaje claro.

### 3.3 Recomendador (`recommender.py` + `catalog.json`)

Cada corte del catálogo tiene esta forma:

```json
{
  "id": "low_fade_texturizado",
  "nombre": "Low fade texturizado",
  "descripcion": "Degradado bajo con textura y volumen arriba. Alarga visualmente el rostro.",
  "rostros": {"redondo": 3, "cuadrado": 2, "ovalado": 2, "diamante": 1, "corazon": 1, "alargado": -1},
  "tipos_pelo": ["liso", "ondulado"],
  "densidad_min": "media",
  "cubre_entradas": false,
  "bueno_poca_densidad": false,
  "estilo": "moderno",
  "prompt_en": "a low fade haircut with short textured messy hair on top, natural matte finish"
}
```

Catálogo inicial de 12 cortes: low fade texturizado, mid fade + French crop, taper clásico, pompadour con fade, buzz cut, crew cut, side part, fringe largo/curtain, burst fade con rizos, high top fade, twists + taper y mullet moderno.

Puntaje de cada corte:

- **Filtro duro:** si `hair_type` no está en `tipos_pelo`, el corte se descarta.
- `score = rostros[face_shape] * 2`
- **−3** si la densidad del cliente es menor que `densidad_min`
- **+2** si la densidad es baja y el corte tiene `bueno_poca_densidad`
- **+2** si la frente es amplia y el corte tiene `cubre_entradas`
- **+1** si coincide con el estilo preferido (`clasico` o `moderno`)
- Devolver el top 3, cada uno con una lista `razones` en español (por ejemplo, "Favorece mucho el rostro redondo").

### 3.4 Generador (`generator.py`)

- **`MockGenerator`:** devuelve la foto con una franja que dice "SIMULACIÓN (mock): <corte>". Sirve para probar todo el flujo en un PC sin GPU.
- **`QwenGenerator`:**
  - Carga perezosa del pipeline como singleton, con un `threading.Lock` para que haya una sola generación a la vez.
  - Verifica `torch.cuda.is_available()`. Si no hay GPU, lanza `RuntimeError` con un mensaje claro.
  - Cuantización con `diffusers.quantizers.PipelineQuantizationConfig`:
    - `quant_backend="bitsandbytes_4bit"`
    - `quant_kwargs={"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_compute_dtype": torch.bfloat16}`
    - `components_to_quantize=["transformer", "text_encoder"]`
  - Con `QWEN_CPU_OFFLOAD=1`, llamar a `pipe.enable_model_cpu_offload()`; si no, `pipe.to("cuda")`.
  - Si hay LoRA Lightning: `pipe.load_lora_weights(repo, weight_name=file)`, `num_inference_steps=LIGHTNING_STEPS` (8 por defecto) y `true_cfg_scale=1.0`.
  - Redimensionar la imagen a `GEN_MAX_SIDE` en múltiplos de 16.
  - Usar una semilla fija (42) para que los resultados sean reproducibles.
  - Prompt:

    ```
    Change only the hairstyle of this man to {prompt_en}. Keep exactly the same face, identity,
    facial features, skin tone, facial hair, expression, natural hair color, clothing, lighting,
    camera angle and background. Realistic photo.
    ```

  - Negative prompt: `different person, changed face, deformed face, cartoon, blurry, extra ears`
  - Opcional: una imagen de referencia del corte (por ejemplo, un trabajo real del barbero). Se pasa como segunda imagen en `image=[foto, referencia]` y se agrega al prompt: *"Use the hairstyle shown in the second image as reference."*
  - Parámetros revisados contra el código de `diffusers` 0.43 (`QwenImageEditPlusPipeline`): `true_cfg_scale` vale 4.0 por defecto y solo actúa si hay `negative_prompt`; si el modelo no está destilado por *guidance*, `diffusers` ignora `guidance_scale` (por eso `QWEN_GUIDANCE_SCALE` va vacío). Solo procesa una imagen por llamada.
  - **Pendiente:** confirmar en la *model card* de Hugging Face de Qwen-Image-Edit-2511 los pasos recomendados. No se pudo abrir desde el entorno donde se construyó el proyecto.

### 3.5 API (`main.py`)

| Método | Ruta | Entrada | Salida |
|---|---|---|---|
| GET | `/health` | — | `{ok, generator, sessions}` |
| GET | `/catalog` | — | lista de cortes |
| POST | `/analyze` | multipart: `frontal` (obligatoria), `perfil`, `superior`, `hair_type`, `style_pref`, `consent` | `{session_id, analysis, recommendations}` |
| POST | `/generate` | JSON `{session_id, cut_id, reference_base64?}` | `{cut_id, image_base64, mime, seconds, backend}` |
| DELETE | `/session/{id}` | — | `{deleted: true}` |

Reglas de la API:

- Sin `consent=true`, responder **400**.
- Las sesiones viven **solo en memoria** (nada de fotos en disco) y se borran pasados `SESSION_TTL_MIN` minutos.
- Correr el análisis y la generación con `run_in_threadpool`.
- Activar CORS abierto: es un prototipo en red local.

### 3.6 Demo Gradio (`demo_gradio.py`)

- **Entradas:** foto frontal (obligatoria), perfil y superior (opcionales), tipo de pelo y estilo preferido.
- **Botón "Analizar":** muestra la forma del rostro, las métricas en una tabla, los avisos y el top 3 con sus razones.
- **Botones "Generar corte 1/2/3":** muestran la imagen generada junto al tiempo que tardó.
- Debe reutilizar directamente `FaceAnalyzer`, `recommend` y `get_generator`, sin pasar por HTTP.
- Correr en `http://127.0.0.1:7860`.

---

## 4. Especificación de la app (Expo)

**Flujo:** Consentimiento → Captura (3 fotos) → Datos del barbero → Resultados

1. **ConsentScreen:** texto corto explicando que las fotos se usan solo para recomendar el corte y se borran en 30 minutos, con un checkbox obligatorio.
2. **CaptureScreen:** `CameraView` de `expo-camera` con cámara frontal o trasera y una **silueta guía superpuesta** (un óvalo para la frontal, una cabeza de lado para el perfil y la coronilla para la superior). Muestra un indicador del paso (1/3, 2/3, 3/3), permite repetir cada foto y usa `takePictureAsync({ quality: 0.7 })`. La foto frontal es obligatoria y las otras dos se pueden saltar.
3. **BarberInputScreen:** tipo de pelo (liso, ondulado o crespo) y estilo (clásico o moderno), con botones tipo chip.
4. **ResultsScreen:**
   - Forma del rostro y avisos.
   - 3 tarjetas, cada una con nombre, descripción, razones y el botón **"Ver cómo me queda"**. Al tocarlo se llama a `/generate`, se muestra un spinner (puede tardar de 30 s a varios minutos en GPU local) y luego la imagen con la etiqueta **"Simulación"**.
   - Botón "Nuevo cliente", que llama a `DELETE /session` y vuelve al inicio.
5. **`src/config.ts`:** `API_URL` apunta a la IP local del PC (por ejemplo, `http://192.168.1.50:8000`).
6. Las llamadas usan `fetch` con `FormData` y un timeout largo para `/generate` (unos 10 minutos).

Dependencias (ya están en `package.json`, basta con `npm install`):

- `expo-camera` y `expo-image-manipulator` (reduce las fotos a 1600 px antes de subirlas).
- `react-native-svg` para las siluetas y `react-native-safe-area-context` para los bordes de la pantalla.
- `react-dom` y `react-native-web`: permiten abrir la app en el navegador del PC para probarla.

Para agregar otra librería usa siempre `npx expo install <paquete>`, que elige la versión compatible con el SDK.

---

## 5. Guía de instalación (Windows + Anaconda)

### Paso 0: Requisitos

- **Para probar el flujo:** cualquier PC, sin GPU (modo `mock`).
- **Para generar imágenes reales:**
  - GPU **NVIDIA** con **12 GB de VRAM o más** (16 GB recomendado)
  - 32 GB de RAM o más
  - Unos **60 GB libres** en disco para el modelo
- Para saber si tienes GPU y cuánta VRAM, abre una terminal y ejecuta `nvidia-smi`.

### Paso 1: Crear el entorno

```bash
cd %USERPROFILE%\Desktop\proyectos\app_peluqueria\backend
conda create -n barber python=3.11 -y
conda activate barber
pip install -r requirements.txt
python scripts\download_models.py
copy .env.example .env
```

### Paso 2: Probar en modo mock (sin GPU)

```bash
python demo_gradio.py
```

Abre http://127.0.0.1:7860, sube una selfie frontal y presiona "Analizar". Revisa que la forma del rostro y las recomendaciones tengan sentido.

Opcional: corre las pruebas automáticas. Con `BARBER_TEST_FACE` también prueba el flujo completo con una foto tuya:

```bash
python -m pytest -q
set BARBER_TEST_FACE=C:\ruta\a\una\selfie.jpg
python -m pytest -q
```

### Paso 3: Activar la GPU

1. Actualiza el driver NVIDIA.
2. Instala PyTorch con CUDA. Saca el comando exacto de https://pytorch.org/get-started/locally/ eligiendo Windows, pip y la versión de CUDA más reciente que ofrezcan. Por ejemplo:

   ```bash
   pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
   ```

3. Instala las dependencias de generación:

   ```bash
   pip install -r requirements-gpu.txt
   ```

4. Verifica que PyTorch ve la GPU:

   ```bash
   python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
   ```

5. En el archivo `.env`, cambia a `GENERATOR_BACKEND=qwen` y ajusta `QWEN_QUANT` según tu VRAM.
6. Corre de nuevo `python demo_gradio.py`. La **primera generación descarga el modelo** desde Hugging Face y tarda bastante; las siguientes ya usan la copia local.
   - Si te aparece un error de acceso, ejecuta `huggingface-cli login`.
   - Opcional: para guardar el modelo en otro disco, define la variable de entorno `HF_HOME=D:\hf-cache`.

### Paso 4: Acelerar (opcional)

- Busca en Hugging Face un **LoRA "Lightning" para Qwen-Image-Edit-2511**. Pon su repositorio y nombre de archivo en `LIGHTNING_LORA_REPO` y `LIGHTNING_LORA_FILE`. Con eso genera en ~8 pasos en vez de 30.
- Si tienes 24 GB de VRAM o más, pon `QWEN_CPU_OFFLOAD=0` para que sea más rápido.
- Si `bitsandbytes` da problemas en Windows, usa **WSL2 (Ubuntu)**, donde funciona sin líos.

### Paso 5: Levantar la API

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Abre http://localhost:8000/docs para probar los endpoints. Si Windows pregunta, permite el puerto 8000 en el firewall para **redes privadas**.

### Paso 6: Correr la app

```bash
cd ..\mobile
npm install
npx expo start
```

1. Busca la IP de tu PC con `ipconfig` (es la "Dirección IPv4").
2. Ponla en `src/config.ts`.
3. Abre la app en el celular con **Expo Go** (actualizado: el proyecto usa Expo SDK 58). El celular y el PC deben estar en la **misma red Wi-Fi**.
4. En la primera pantalla verás "● Servidor conectado" si la app llega a la API.

Para probarla sin celular, presiona `w` en la terminal de Expo (o corre `npx expo start --web`): se abre en el navegador y usa la webcam del PC. En ese caso puedes poner `http://localhost:8000` en `src/config.ts`.

---

## 6. Problemas comunes

| Síntoma | Solución |
|---|---|
| "No se detectó un rostro" | Más luz, cara de frente, sin gorra y que la cara ocupe al menos un tercio de la foto. |
| `CUDA out of memory` | Usa `QWEN_QUANT=4bit` y `QWEN_CPU_OFFLOAD=1`, y baja `GEN_MAX_SIDE` a 768. |
| La cara cambia en la imagen generada | Refuerza el prompt de preservación, baja los pasos o usa una foto de referencia del corte. A futuro: validar con InsightFace (ver la sección 8). |
| La app no conecta | Revisa la IP en `config.ts`, el firewall y que ambos estén en la misma Wi-Fi. |
| Expo Go dice que el proyecto usa otro SDK | Actualiza Expo Go desde la tienda de apps (el proyecto usa SDK 58). |
| Formas de rostro raras | Calibra los umbrales (sección 7). |

---

## 7. Calibrar la clasificación del rostro

1. Junta entre 30 y 50 fotos frontales y etiqueta a mano la forma de cada rostro (idealmente con ayuda de un barbero).
2. Guarda las métricas de cada foto en un CSV.
3. Ajusta los umbrales, o entrena un árbol de decisión o una regresión logística sobre las 4 métricas.
4. Reemplaza `classify()` por el modelo entrenado.

---

## 8. Roadmap

- [ ] **Validación de identidad:** comparar embeddings de InsightFace entre la foto original y la generada, y regenerar si la similitud baja de un umbral.
- [ ] **Cola de trabajos** (Redis + RQ o Celery) para que la app no espere con la conexión abierta.
- [ ] **Catálogo por barbería:** que cada barbero suba fotos de sus propios cortes y se usen como referencia.
- [ ] **Feedback:** guardar el corte elegido y la satisfacción del cliente, para luego entrenar un modelo de ranking.
- [ ] Mejor análisis del perfil (forma de la cabeza, coronilla) y un clasificador de densidad entrenado.
- [ ] Probar HairFastGAN como generador rápido (menos de 1 s), comparando calidad y velocidad contra Qwen.
- [ ] Despliegue en una GPU en la nube o en Azure cuando haya más de una barbería.

---

## 9. Privacidad (Colombia)

Las fotos del rostro son **datos biométricos**, que la Ley 1581 de 2012 trata como **datos sensibles**. Por eso el proyecto:

- Pide **consentimiento explícito** antes de procesar cualquier foto.
- Procesa las fotos **en el PC local** y solo en memoria.
- **Borra** las fotos a los 30 minutos o al tocar "Nuevo cliente".

Antes de lanzarlo comercialmente, revisa la política de tratamiento de datos con un abogado.
