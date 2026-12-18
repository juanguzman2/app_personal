/**
 * Dirección del backend (el PC con la GPU) en la red local.
 *
 * 1. En el PC ejecuta `ipconfig` y copia la "Dirección IPv4" (por ejemplo 192.168.1.50).
 * 2. Ponla abajo, con el puerto 8000.
 *
 * También puedes definir EXPO_PUBLIC_API_URL en mobile/.env sin tocar este archivo.
 */
export const API_URL: string = (process.env.EXPO_PUBLIC_API_URL ?? 'http://192.168.1.50:8000').replace(/\/+$/, '');

/** Tiempos máximos de espera (ms). La generación en GPU local puede tardar varios minutos. */
export const TIMEOUTS = {
  health: 5_000,
  analyze: 120_000,
  generate: 10 * 60_000,
  delete: 5_000,
};

/** Las fotos se reducen a este lado mayor antes de subirlas (más rápido por Wi-Fi). */
export const UPLOAD_MAX_SIDE = 1600;
