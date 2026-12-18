import { useState } from 'react';
import { Image, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { analyze, ApiError, type AnalyzeResponse, type HairType, type PhotoKey, type Photos, type StylePref } from '../api';
import { Button, C, Chip, Notice } from '../ui';

const HAIR: { value: HairType; label: string }[] = [
  { value: 'liso', label: 'Liso' },
  { value: 'ondulado', label: 'Ondulado' },
  { value: 'crespo', label: 'Crespo' },
];

const STYLE: { value: StylePref; label: string }[] = [
  { value: 'clasico', label: 'Clásico' },
  { value: 'moderno', label: 'Moderno' },
  { value: '', label: 'Sin preferencia' },
];

const THUMBS: { key: PhotoKey; label: string }[] = [
  { key: 'frontal', label: 'Frontal' },
  { key: 'perfil', label: 'Perfil' },
  { key: 'superior', label: 'Superior' },
];

type Props = {
  photos: Photos;
  onBack: () => void;
  onAnalyzed: (result: AnalyzeResponse) => void;
};

export default function BarberInputScreen({ photos, onBack, onAnalyzed }: Props) {
  const [hairType, setHairType] = useState<HairType | null>(null);
  const [style, setStyle] = useState<StylePref>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!hairType) return;
    setLoading(true);
    setError(null);
    try {
      onAnalyzed(await analyze(photos, hairType, style));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Ocurrió un error inesperado al analizar.');
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={s.root}>
      <ScrollView contentContainerStyle={s.content}>
        <Text style={s.title}>Datos del barbero</Text>

        <View style={s.thumbs}>
          {THUMBS.map(({ key, label }) => (
            <View key={key} style={s.thumbBox}>
              {photos[key] ? (
                <Image source={{ uri: photos[key] }} style={s.thumb} />
              ) : (
                <View style={[s.thumb, s.thumbEmpty]}>
                  <Text style={s.thumbEmptyText}>Omitida</Text>
                </View>
              )}
              <Text style={s.thumbLabel}>{label}</Text>
            </View>
          ))}
        </View>

        <Text style={s.label}>Tipo de pelo</Text>
        <View style={s.chips}>
          {HAIR.map((h) => (
            <Chip key={h.value} label={h.label} selected={hairType === h.value} onPress={() => setHairType(h.value)} />
          ))}
        </View>

        <Text style={s.label}>Estilo que prefiere el cliente</Text>
        <View style={s.chips}>
          {STYLE.map((st) => (
            <Chip key={st.label} label={st.label} selected={style === st.value} onPress={() => setStyle(st.value)} />
          ))}
        </View>

        {error && <Notice text={error} tone="danger" />}

        <Button
          title={hairType ? 'Analizar y recomendar' : 'Elige el tipo de pelo'}
          onPress={submit}
          disabled={!hairType}
          loading={loading}
        />
        {loading && <Text style={s.hint}>Analizando el rostro y el cabello…</Text>}
        <Button title="‹ Volver a las fotos" variant="ghost" onPress={onBack} disabled={loading} />
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  content: { padding: 22, gap: 16 },
  title: { color: C.text, fontSize: 28, fontWeight: '800', marginTop: 8 },
  thumbs: { flexDirection: 'row', gap: 10 },
  thumbBox: { flex: 1, alignItems: 'center', gap: 6 },
  thumb: { width: '100%', aspectRatio: 3 / 4, borderRadius: 12, backgroundColor: C.card },
  thumbEmpty: { alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: C.border, borderStyle: 'dashed' },
  thumbEmptyText: { color: C.muted, fontSize: 13 },
  thumbLabel: { color: C.muted, fontSize: 13 },
  label: { color: C.text, fontSize: 17, fontWeight: '700', marginTop: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  hint: { color: C.muted, textAlign: 'center', fontSize: 14 },
});
