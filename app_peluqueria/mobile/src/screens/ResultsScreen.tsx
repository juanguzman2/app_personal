import { useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Image, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { ApiError, generate, type AnalyzeResponse, type Recommendation } from '../api';
import { Button, C, Notice } from '../ui';

type GenState =
  | { status: 'idle' }
  | { status: 'loading'; startedAt: number }
  | { status: 'done'; uri: string; seconds: number; backend: string }
  | { status: 'error'; message: string };

type Props = {
  result: AnalyzeResponse;
  onNewClient: () => void;
};

export default function ResultsScreen({ result, onNewClient }: Props) {
  const { analysis, recommendations, session_id } = result;
  const [gens, setGens] = useState<Record<string, GenState>>({});
  const generando = Object.values(gens).some((g) => g.status === 'loading');

  const run = async (cut: Recommendation) => {
    setGens((g) => ({ ...g, [cut.id]: { status: 'loading', startedAt: Date.now() } }));
    try {
      const r = await generate(session_id, cut.id);
      setGens((g) => ({
        ...g,
        [cut.id]: { status: 'done', uri: `data:${r.mime};base64,${r.image_base64}`, seconds: r.seconds, backend: r.backend },
      }));
    } catch (e) {
      const message = e instanceof ApiError ? e.message : 'No se pudo generar la imagen.';
      setGens((g) => ({ ...g, [cut.id]: { status: 'error', message } }));
    }
  };

  const confirmNewClient = () => {
    if (Platform.OS === 'web') {
      // react-native-web no muestra Alert con botones
      if (window.confirm('Se borrarán las fotos y los resultados de este cliente.')) onNewClient();
      return;
    }
    Alert.alert('Nuevo cliente', 'Se borrarán las fotos y los resultados de este cliente.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Borrar y empezar', style: 'destructive', onPress: onNewClient },
    ]);
  };

  return (
    <SafeAreaView style={s.root}>
      <ScrollView contentContainerStyle={s.content}>
        <Text style={s.kicker}>Forma del rostro</Text>
        <Text style={s.title}>{analysis.face_shape_label}</Text>
        <View style={s.tags}>
          <Text style={s.tag}>Frente {analysis.frente}</Text>
          <Text style={s.tag}>Densidad {analysis.densidad}</Text>
          <Text style={s.tag}>{analysis.fotos.length}/3 fotos</Text>
        </View>

        {analysis.avisos.map((a) => (
          <Notice key={a} text={`⚠︎ ${a}`} />
        ))}

        <Text style={s.section}>Top {recommendations.length} cortes</Text>
        {recommendations.length === 0 && (
          <Notice text="Ningún corte del catálogo aplica a este tipo de pelo." tone="danger" />
        )}

        {recommendations.map((cut, i) => (
          <CutCard
            key={cut.id}
            rank={i + 1}
            cut={cut}
            state={gens[cut.id] ?? { status: 'idle' }}
            blocked={generando}
            onGenerate={() => run(cut)}
          />
        ))}

        <Button title="Nuevo cliente" variant="secondary" onPress={confirmNewClient} style={{ marginTop: 8 }} />
        <Text style={s.footer}>Las fotos se borran solas del servidor en 30 minutos.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

function CutCard({
  rank,
  cut,
  state,
  blocked,
  onGenerate,
}: {
  rank: number;
  cut: Recommendation;
  state: GenState;
  blocked: boolean;
  onGenerate: () => void;
}) {
  return (
    <View style={s.card}>
      <View style={s.cardHead}>
        <Text style={s.rank}>{rank}</Text>
        <Text style={s.cutName}>{cut.nombre}</Text>
      </View>
      <Text style={s.desc}>{cut.descripcion}</Text>
      <View style={{ gap: 4 }}>
        {cut.razones.map((r) => (
          <Text key={r} style={s.reason}>
            • {r}
          </Text>
        ))}
      </View>

      {state.status === 'loading' && <Generating startedAt={state.startedAt} />}

      {state.status === 'done' && (
        <View style={s.imgWrap}>
          <Image source={{ uri: state.uri }} style={s.img} resizeMode="contain" />
          <Text style={s.simBadge}>Simulación</Text>
          <Text style={s.imgInfo}>
            {state.seconds.toFixed(1)} s · {state.backend === 'mock' ? 'modo prueba (sin GPU)' : state.backend}
          </Text>
        </View>
      )}

      {state.status === 'error' && <Notice text={state.message} tone="danger" />}

      {state.status !== 'loading' && (
        <Button
          title={state.status === 'done' ? 'Generar otra vez' : state.status === 'error' ? 'Reintentar' : 'Ver cómo me queda'}
          variant={state.status === 'done' ? 'secondary' : 'primary'}
          onPress={onGenerate}
          disabled={blocked}
        />
      )}
      {blocked && state.status !== 'loading' && (
        <Text style={s.waitHint}>Espera a que termine la simulación en curso.</Text>
      )}
    </View>
  );
}

function Generating({ startedAt }: { startedAt: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const secs = Math.max(0, Math.round((now - startedAt) / 1000));
  const mm = Math.floor(secs / 60);
  const ss = String(secs % 60).padStart(2, '0');
  return (
    <View style={s.loading}>
      <ActivityIndicator color={C.accent} size="large" />
      <Text style={s.loadingText}>
        Generando imagen… {mm}:{ss}
      </Text>
      <Text style={s.loadingHint}>En la GPU del PC puede tardar de 30 s a varios minutos.</Text>
    </View>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  content: { padding: 20, gap: 14, paddingBottom: 40 },
  kicker: { color: C.muted, fontSize: 14, marginTop: 8, textTransform: 'uppercase', letterSpacing: 1 },
  title: { color: C.text, fontSize: 34, fontWeight: '800' },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tag: {
    color: C.text,
    backgroundColor: C.card,
    borderColor: C.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 5,
    fontSize: 13,
    overflow: 'hidden',
  },
  section: { color: C.text, fontSize: 20, fontWeight: '800', marginTop: 8 },
  card: { backgroundColor: C.card, borderRadius: 18, padding: 16, gap: 12, borderWidth: 1, borderColor: C.border },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  rank: {
    color: C.accentText,
    backgroundColor: C.accent,
    width: 30,
    height: 30,
    borderRadius: 15,
    textAlign: 'center',
    lineHeight: 30,
    fontWeight: '900',
    overflow: 'hidden',
  },
  cutName: { color: C.text, fontSize: 19, fontWeight: '800', flex: 1 },
  desc: { color: '#d4d4d8', fontSize: 15, lineHeight: 21 },
  reason: { color: C.muted, fontSize: 14, lineHeight: 20 },
  loading: { alignItems: 'center', paddingVertical: 18, gap: 8 },
  loadingText: { color: C.text, fontSize: 16, fontWeight: '600' },
  loadingHint: { color: C.muted, fontSize: 13, textAlign: 'center' },
  imgWrap: { borderRadius: 14, overflow: 'hidden', backgroundColor: '#000' },
  img: { width: '100%', aspectRatio: 3 / 4 },
  simBadge: {
    position: 'absolute',
    top: 10,
    left: 10,
    color: C.accentText,
    backgroundColor: C.accent,
    fontWeight: '800',
    fontSize: 12,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 999,
    overflow: 'hidden',
  },
  imgInfo: { color: C.muted, fontSize: 12, padding: 8, textAlign: 'center' },
  waitHint: { color: C.muted, fontSize: 12, textAlign: 'center' },
  footer: { color: C.muted, fontSize: 12, textAlign: 'center' },
});
