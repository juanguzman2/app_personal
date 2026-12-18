import { StyleSheet, View } from 'react-native';
import Svg, { Ellipse, Path, Text as SvgText } from 'react-native-svg';

import type { PhotoKey } from '../api';

const STROKE = {
  stroke: 'rgba(255,255,255,0.9)',
  strokeWidth: 0.8,
  strokeDasharray: '3 2',
  fill: 'none',
} as const;

/** Guía superpuesta a la cámara: óvalo (frontal), cabeza de lado (perfil) o coronilla (superior). */
export function Silhouette({ kind }: { kind: PhotoKey }) {
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      <Svg width="100%" height="100%" viewBox="0 0 100 140" preserveAspectRatio="xMidYMid meet">
        {kind === 'frontal' && <Frontal />}
        {kind === 'perfil' && <Perfil />}
        {kind === 'superior' && <Superior />}
      </Svg>
    </View>
  );
}

function Frontal() {
  return (
    <>
      <Ellipse cx={50} cy={62} rx={27} ry={36} {...STROKE} />
      {/* hombros */}
      <Path d="M 14 128 C 18 108 34 102 50 102 C 66 102 82 108 86 128" {...STROKE} />
    </>
  );
}

function Perfil() {
  // Cabeza mirando a la izquierda: frente, nariz, labios, mentón, nuca
  return (
    <>
      <Path
        d={
          'M 42 130 L 42 104 C 34 102 27 98 25 92 C 23 88 23 85 22 82 C 20 80 20 78 22 76 ' +
          'C 20 74 20 72 22 71 L 16 66 C 15 64 17 62 20 58 C 21 52 22 46 24 40 ' +
          'C 28 24 42 16 56 16 C 74 16 86 30 86 50 C 86 66 80 76 76 84 C 74 94 74 104 72 130'
        }
        {...STROKE}
      />
      {/* oreja */}
      <Ellipse cx={62} cy={60} rx={5} ry={8} {...STROKE} />
    </>
  );
}

function Superior() {
  // Cabeza vista desde arriba: la frente queda arriba, la coronilla atrás
  return (
    <>
      <Ellipse cx={50} cy={72} rx={30} ry={40} {...STROKE} />
      {/* orejas */}
      <Ellipse cx={19} cy={76} rx={3} ry={7} {...STROKE} />
      <Ellipse cx={81} cy={76} rx={3} ry={7} {...STROKE} />
      {/* remolino de la coronilla */}
      <Path d="M 52 92 C 56 92 57 88 54 86 C 50 84 46 88 48 93 C 50 98 58 98 61 92" {...STROKE} />
      <SvgText x={50} y={27} fontSize={5} fill="rgba(255,255,255,0.9)" textAnchor="middle">
        frente
      </SvgText>
    </>
  );
}
