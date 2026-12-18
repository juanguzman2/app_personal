import { CameraView, useCameraPermissions, type CameraType } from 'expo-camera';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import { useRef, useState } from 'react';
import { ActivityIndicator, Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import type { PhotoKey, Photos } from '../api';
import { Silhouette } from '../components/Silhouette';
import { UPLOAD_MAX_SIDE } from '../config';
import { Button, C, Notice } from '../ui';

const STEPS: { key: PhotoKey; titulo: string; ayuda: string; obligatoria: boolean }[] = [
  {
    key: 'frontal',
    titulo: 'Foto frontal',
    ayuda: 'Cara de frente, sin gorra y con buena luz. Encaja la cara en el óvalo.',
    obligatoria: true,
  },
  {
    key: 'perfil',
    titulo: 'Foto de perfil',
    ayuda: 'Cliente de lado, mostrando la oreja, la patilla y la nuca.',
    obligatoria: false,
  },
  {
    key: 'superior',
    titulo: 'Foto superior',
    ayuda: 'Desde arriba de la cabeza, mostrando la coronilla. La frente va hacia arriba de la pantalla.',
    obligatoria: false,
  },
];

type Props = {
  initial?: Photos;
  onDone: (photos: Photos) => void;
  onCancel: () => void;
};

/** Reduce la foto antes de subirla: menos datos por Wi-Fi y el análisis no pierde precisión. */
async function shrink(uri: string, width: number, height: number): Promise<string> {
  if (Math.max(width, height) <= UPLOAD_MAX_SIDE) return uri;
  const size = width >= height ? { width: UPLOAD_MAX_SIDE } : { height: UPLOAD_MAX_SIDE };
  const rendered = await ImageManipulator.manipulate(uri).resize(size).renderAsync();
  const saved = await rendered.saveAsync({ compress: 0.85, format: SaveFormat.JPEG });
  return saved.uri;
}

export default function CaptureScreen({ initial, onDone, onCancel }: Props) {
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef<CameraView>(null);
  const [index, setIndex] = useState(0);
  const [photos, setPhotos] = useState<Photos>(initial ?? {});
  const [facing, setFacing] = useState<CameraType>('back');
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<{ uri: string; width: number; height: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const step = STEPS[index];

  const next = (updated: Photos) => {
    setPreview(null);
    setError(null);
    if (index < STEPS.length - 1) setIndex(index + 1);
    else onDone(updated);
  };

  const back = () => {
    setPreview(null);
    setError(null);
    if (index === 0) onCancel();
    else setIndex(index - 1);
  };

  const take = async () => {
    if (!cameraRef.current || !ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      const pic = await cameraRef.current.takePictureAsync({ quality: 0.7 });
      setPreview({ uri: pic.uri, width: pic.width, height: pic.height });
      setReady(false); // la cámara se desmonta durante la vista previa; al volver avisa otra vez
    } catch {
      setError('No se pudo tomar la foto. Intenta de nuevo.');
    } finally {
      setBusy(false);
    }
  };

  const accept = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      const uri = await shrink(preview.uri, preview.width, preview.height);
      const updated = { ...photos, [step.key]: uri };
      setPhotos(updated);
      next(updated);
    } catch {
      setError('No se pudo procesar la foto. Tómala de nuevo.');
    } finally {
      setBusy(false);
    }
  };

  const skip = () => {
    const updated = { ...photos };
    delete updated[step.key];
    setPhotos(updated);
    next(updated);
  };

  // ── Permisos ──
  if (!permission) {
    return (
      <View style={[s.root, s.center]}>
        <ActivityIndicator color={C.accent} />
      </View>
    );
  }
  if (!permission.granted) {
    return (
      <SafeAreaView style={[s.root, s.center, { padding: 24, gap: 16 }]}>
        <Text style={s.permTitle}>Necesitamos la cámara</Text>
        <Text style={s.permText}>Para tomar las fotos del cliente hay que permitir el acceso a la cámara.</Text>
        <Button title="Dar permiso" onPress={requestPermission} />
        <Button title="Volver" variant="ghost" onPress={onCancel} />
      </SafeAreaView>
    );
  }

  const yaTomada = photos[step.key];

  return (
    <View style={s.root}>
      {/* ── Cámara o vista previa ── */}
      <View style={s.viewport}>
        {preview ? (
          <Image source={{ uri: preview.uri }} style={StyleSheet.absoluteFill} resizeMode="contain" />
        ) : (
          <>
            <CameraView
              ref={cameraRef}
              style={StyleSheet.absoluteFill}
              facing={facing}
              onCameraReady={() => setReady(true)}
            />
            <Silhouette kind={step.key} />
          </>
        )}
      </View>

      {/* ── Barra superior ── */}
      <SafeAreaView edges={['top']} style={s.top} pointerEvents="box-none">
        <View style={s.topRow}>
          <Pressable onPress={back} hitSlop={12} style={s.backBtn}>
            <Text style={s.backText}>‹ {index === 0 ? 'Salir' : 'Atrás'}</Text>
          </Pressable>
          <Text style={s.stepBadge}>
            {index + 1}/{STEPS.length}
          </Text>
        </View>
        <Text style={s.stepTitle}>
          {step.titulo}
          {step.obligatoria ? '' : ' (opcional)'}
        </Text>
        <Text style={s.stepHelp}>{preview ? '¿Se ve bien? Puedes repetirla.' : step.ayuda}</Text>
        {error && (
          <View style={{ marginTop: 10 }}>
            <Notice text={error} tone="danger" />
          </View>
        )}
      </SafeAreaView>

      {/* ── Controles ── */}
      <SafeAreaView edges={['bottom']} style={s.bottom}>
        {preview ? (
          <View style={s.row}>
            <Button title="Repetir" variant="secondary" onPress={() => setPreview(null)} style={s.flex} />
            <Button title="Usar foto" onPress={accept} loading={busy} style={s.flex} />
          </View>
        ) : (
          <View style={s.controls}>
            <Pressable
              onPress={() => setFacing((f) => (f === 'back' ? 'front' : 'back'))}
              style={s.sideBtn}
              hitSlop={8}
            >
              <Text style={s.sideText}>↻{'\n'}Girar</Text>
            </Pressable>

            <Pressable
              accessibilityLabel="Tomar foto"
              onPress={take}
              disabled={!ready || busy}
              style={({ pressed }) => [s.shutter, (!ready || busy) && { opacity: 0.4 }, pressed && { opacity: 0.7 }]}
            >
              {busy ? <ActivityIndicator color={C.accentText} /> : <View style={s.shutterInner} />}
            </Pressable>

            {step.obligatoria ? (
              yaTomada ? (
                <Pressable onPress={() => next(photos)} style={s.sideBtn} hitSlop={8}>
                  <Text style={s.sideText}>Usar{'\n'}anterior</Text>
                </Pressable>
              ) : (
                <View style={s.sideBtn} />
              )
            ) : (
              <Pressable onPress={yaTomada ? () => next(photos) : skip} style={s.sideBtn} hitSlop={8}>
                <Text style={s.sideText}>{yaTomada ? 'Usar\nanterior' : 'Saltar\n›'}</Text>
              </Pressable>
            )}
          </View>
        )}
      </SafeAreaView>
    </View>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#000' },
  center: { alignItems: 'center', justifyContent: 'center', backgroundColor: C.bg },
  viewport: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 },
  permTitle: { color: C.text, fontSize: 22, fontWeight: '700', textAlign: 'center' },
  permText: { color: C.muted, fontSize: 16, textAlign: 'center', lineHeight: 22 },
  top: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    paddingHorizontal: 18,
    paddingBottom: 14,
    backgroundColor: 'rgba(0,0,0,0.55)',
  },
  topRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 6 },
  backBtn: { paddingVertical: 6 },
  backText: { color: C.text, fontSize: 17, fontWeight: '600' },
  stepBadge: {
    color: C.accentText,
    backgroundColor: C.accent,
    fontWeight: '800',
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 999,
    overflow: 'hidden',
  },
  stepTitle: { color: C.text, fontSize: 22, fontWeight: '800', marginTop: 8 },
  stepHelp: { color: '#e4e4e7', fontSize: 15, marginTop: 4, lineHeight: 21 },
  bottom: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    paddingHorizontal: 18,
    paddingTop: 16,
    paddingBottom: 12,
    backgroundColor: 'rgba(0,0,0,0.55)',
  },
  row: { flexDirection: 'row', gap: 12, paddingBottom: 6 },
  flex: { flex: 1 },
  controls: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 6 },
  sideBtn: { width: 76, alignItems: 'center' },
  sideText: { color: C.text, fontSize: 14, fontWeight: '600', textAlign: 'center' },
  shutter: {
    width: 78,
    height: 78,
    borderRadius: 39,
    borderWidth: 4,
    borderColor: '#fff',
    alignItems: 'center',
    justifyContent: 'center',
  },
  shutterInner: { width: 60, height: 60, borderRadius: 30, backgroundColor: C.accent },
});
