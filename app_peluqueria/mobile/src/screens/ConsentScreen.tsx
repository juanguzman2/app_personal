import { useCallback, useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { health } from '../api';
import { API_URL } from '../config';
import { Button, C } from '../ui';

type ServerState = { status: 'checking' } | { status: 'ok'; generator: string } | { status: 'error' };

export default function ConsentScreen({ onAccept }: { onAccept: () => void }) {
  const [checked, setChecked] = useState(false);
  const [server, setServer] = useState<ServerState>({ status: 'checking' });

  const checkServer = useCallback(() => {
    setServer({ status: 'checking' });
    health()
      .then((h) => setServer({ status: 'ok', generator: h.generator }))
      .catch(() => setServer({ status: 'error' }));
  }, []);

  useEffect(checkServer, [checkServer]);

  return (
    <SafeAreaView style={s.root}>
      <ScrollView contentContainerStyle={s.content}>
        <Text style={s.brand}>✂︎ Barber AI</Text>
        <Text style={s.title}>Antes de empezar</Text>

        <View style={s.card}>
          <Text style={s.p}>
            Vamos a tomar <Text style={s.b}>3 fotos</Text> del cliente (frente, perfil y coronilla) para analizar la
            forma del rostro y el cabello, y recomendar los mejores cortes.
          </Text>
          <Text style={s.p}>
            • Las fotos se usan <Text style={s.b}>solo para recomendar el corte</Text>.{'\n'}• Se procesan en el
            computador de la barbería, solo en memoria.{'\n'}• Se <Text style={s.b}>borran solas en 30 minutos</Text>{' '}
            o al tocar «Nuevo cliente».
          </Text>
          <Text style={s.small}>
            Las fotos del rostro son datos biométricos (datos sensibles, Ley 1581 de 2012). Se necesita la autorización
            del cliente.
          </Text>
        </View>

        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked }}
          onPress={() => setChecked((v) => !v)}
          style={s.checkRow}
        >
          <View style={[s.box, checked && s.boxOn]}>{checked && <Text style={s.tick}>✓</Text>}</View>
          <Text style={s.checkText}>El cliente autoriza que se tomen y procesen sus fotos para este fin.</Text>
        </Pressable>

        <Button title="Continuar" onPress={onAccept} disabled={!checked} />

        <Pressable onPress={checkServer} style={s.server}>
          {server.status === 'checking' && <Text style={s.serverText}>Conectando con el servidor…</Text>}
          {server.status === 'ok' && (
            <Text style={[s.serverText, { color: C.ok }]}>
              ● Servidor conectado · generador {server.generator === 'mock' ? 'de prueba (mock)' : server.generator}
            </Text>
          )}
          {server.status === 'error' && (
            <Text style={[s.serverText, { color: C.danger }]}>
              ● No responde {API_URL}. Toca para reintentar.
            </Text>
          )}
        </Pressable>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  content: { padding: 22, gap: 18 },
  brand: { color: C.accent, fontSize: 18, fontWeight: '700', marginTop: 8 },
  title: { color: C.text, fontSize: 30, fontWeight: '800' },
  card: { backgroundColor: C.card, borderRadius: 16, padding: 18, gap: 12, borderWidth: 1, borderColor: C.border },
  p: { color: C.text, fontSize: 16, lineHeight: 24 },
  b: { fontWeight: '700' },
  small: { color: C.muted, fontSize: 13, lineHeight: 19 },
  checkRow: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 6 },
  box: {
    width: 28,
    height: 28,
    borderRadius: 8,
    borderWidth: 2,
    borderColor: C.muted,
    alignItems: 'center',
    justifyContent: 'center',
  },
  boxOn: { backgroundColor: C.accent, borderColor: C.accent },
  tick: { color: C.accentText, fontSize: 18, fontWeight: '900' },
  checkText: { color: C.text, fontSize: 15, lineHeight: 21, flex: 1 },
  server: { alignItems: 'center', paddingVertical: 8 },
  serverText: { color: C.muted, fontSize: 13, textAlign: 'center' },
});
