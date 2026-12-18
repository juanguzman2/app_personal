import { Platform } from 'react-native';

import { API_URL, TIMEOUTS } from './config';

// ════════════════════ Tipos (espejo de la API de FastAPI) ════════════════════
export type HairType = 'liso' | 'ondulado' | 'crespo';
export type StylePref = 'clasico' | 'moderno' | '';
export type PhotoKey = 'frontal' | 'perfil' | 'superior';
export type Photos = Partial<Record<PhotoKey, string>>; // URIs locales

export interface Analysis {
  face_shape: string;
  face_shape_label: string;
  frente: 'amplia' | 'normal';
  densidad: 'alta' | 'media' | 'baja';
  metrics: Record<string, number | null | Record<string, number>>;
  avisos: string[];
  fotos: PhotoKey[];
}

export interface Recommendation {
  id: string;
  nombre: string;
  descripcion: string;
  estilo: string;
  score: number;
  razones: string[];
}

export interface AnalyzeResponse {
  session_id: string;
  analysis: Analysis;
  recommendations: Recommendation[];
}

export interface GenerateResponse {
  cut_id: string;
  image_base64: string;
  mime: string;
  seconds: number;
  backend: string;
}

export interface HealthResponse {
  ok: boolean;
  generator: string;
  sessions: number;
}

export class ApiError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

// ════════════════════ Petición con timeout largo ════════════════════
// Se usa XMLHttpRequest (y no fetch) porque permite fijar un timeout real en iOS y Android:
// la generación puede pasar minutos sin enviar datos.
function request<T>(method: string, path: string, body: FormData | string | null, timeoutMs: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(method, `${API_URL}${path}`);
    xhr.timeout = timeoutMs;
    if (typeof body === 'string') xhr.setRequestHeader('Content-Type', 'application/json');

    xhr.onload = () => {
      let data: any = null;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        // respuesta que no es JSON
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data as T);
      } else {
        const detail = typeof data?.detail === 'string' ? data.detail : `El servidor respondió con error ${xhr.status}.`;
        reject(new ApiError(detail, xhr.status));
      }
    };
    xhr.ontimeout = () => reject(new ApiError('El servidor tardó demasiado en responder. Intenta de nuevo.'));
    xhr.onerror = () =>
      reject(
        new ApiError(
          `No se pudo conectar con el servidor (${API_URL}). Revisa que la API esté encendida, ` +
            'la IP en src/config.ts y que el celular y el PC estén en la misma Wi-Fi.',
        ),
      );
    xhr.send(body);
  });
}

// ════════════════════ Endpoints ════════════════════
export function health(): Promise<HealthResponse> {
  return request<HealthResponse>('GET', '/health', null, TIMEOUTS.health);
}

export async function analyze(photos: Photos, hairType: HairType, stylePref: StylePref): Promise<AnalyzeResponse> {
  const form = new FormData();
  for (const key of ['frontal', 'perfil', 'superior'] as const) {
    const uri = photos[key];
    if (!uri) continue;
    if (Platform.OS === 'web') {
      // En el navegador la foto es un data:/blob: URI y FormData necesita un Blob de verdad
      form.append(key, await (await fetch(uri)).blob(), `${key}.jpg`);
    } else {
      // En React Native un archivo se adjunta como { uri, name, type }; el tipo de TS espera Blob
      form.append(key, { uri, name: `${key}.jpg`, type: 'image/jpeg' } as unknown as Blob);
    }
  }
  form.append('hair_type', hairType);
  form.append('style_pref', stylePref);
  form.append('consent', 'true');
  return request<AnalyzeResponse>('POST', '/analyze', form, TIMEOUTS.analyze);
}

export function generate(sessionId: string, cutId: string): Promise<GenerateResponse> {
  return request<GenerateResponse>(
    'POST',
    '/generate',
    JSON.stringify({ session_id: sessionId, cut_id: cutId }),
    TIMEOUTS.generate,
  );
}

export function deleteSession(sessionId: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>('DELETE', `/session/${encodeURIComponent(sessionId)}`, null, TIMEOUTS.delete);
}
