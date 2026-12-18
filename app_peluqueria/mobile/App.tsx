import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { BackHandler } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { deleteSession, type AnalyzeResponse, type Photos } from './src/api';
import BarberInputScreen from './src/screens/BarberInputScreen';
import CaptureScreen from './src/screens/CaptureScreen';
import ConsentScreen from './src/screens/ConsentScreen';
import ResultsScreen from './src/screens/ResultsScreen';

// Flujo: Consentimiento → Captura (3 fotos) → Datos del barbero → Resultados
type Step = 'consent' | 'capture' | 'barber' | 'results';

export default function App() {
  const [step, setStep] = useState<Step>('consent');
  const [photos, setPhotos] = useState<Photos>({});
  const [result, setResult] = useState<AnalyzeResponse | null>(null);

  const newClient = () => {
    if (result) deleteSession(result.session_id).catch(() => {}); // si falla, el servidor la borra a los 30 min
    setPhotos({});
    setResult(null);
    setStep('consent');
  };

  // Botón "atrás" de Android: retrocede un paso en vez de cerrar la app
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (step === 'capture') setStep('consent');
      else if (step === 'barber') setStep('capture');
      else return false; // en consentimiento y resultados, comportamiento normal
      return true;
    });
    return () => sub.remove();
  }, [step]);

  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      {step === 'consent' && <ConsentScreen onAccept={() => setStep('capture')} />}
      {step === 'capture' && (
        <CaptureScreen
          initial={photos}
          onCancel={() => setStep('consent')}
          onDone={(p) => {
            setPhotos(p);
            setStep('barber');
          }}
        />
      )}
      {step === 'barber' && (
        <BarberInputScreen
          photos={photos}
          onBack={() => setStep('capture')}
          onAnalyzed={(r) => {
            setResult(r);
            setStep('results');
          }}
        />
      )}
      {step === 'results' && result && <ResultsScreen result={result} onNewClient={newClient} />}
    </SafeAreaProvider>
  );
}
