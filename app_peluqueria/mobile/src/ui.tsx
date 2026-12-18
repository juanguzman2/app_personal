import { ActivityIndicator, Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';

// ════════════════════ Paleta ════════════════════
export const C = {
  bg: '#0f0f11',
  card: '#1a1a1e',
  border: '#2d2d33',
  text: '#f4f4f5',
  muted: '#a1a1aa',
  accent: '#e3b341',
  accentText: '#1c1500',
  danger: '#f87171',
  dangerBg: '#3a1717',
  warn: '#fbbf24',
  warnBg: '#3a2e0c',
  ok: '#4ade80',
};

// ════════════════════ Botón ════════════════════
type ButtonProps = {
  title: string;
  onPress: () => void;
  variant?: 'primary' | 'secondary' | 'ghost';
  disabled?: boolean;
  loading?: boolean;
  style?: StyleProp<ViewStyle>;
};

export function Button({ title, onPress, variant = 'primary', disabled, loading, style }: ButtonProps) {
  const inactive = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!inactive }}
      onPress={onPress}
      disabled={inactive}
      style={({ pressed }) => [
        s.btn,
        variant === 'primary' && s.btnPrimary,
        variant === 'secondary' && s.btnSecondary,
        variant === 'ghost' && s.btnGhost,
        inactive && s.btnDisabled,
        pressed && !inactive && s.btnPressed,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={variant === 'primary' ? C.accentText : C.text} />
      ) : (
        <Text style={[s.btnText, variant === 'primary' && s.btnTextPrimary]}>{title}</Text>
      )}
    </Pressable>
  );
}

// ════════════════════ Chip ════════════════════
export function Chip({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[s.chip, selected && s.chipSelected]}
    >
      <Text style={[s.chipText, selected && s.chipTextSelected]}>{label}</Text>
    </Pressable>
  );
}

// ════════════════════ Avisos ════════════════════
export function Notice({ text, tone = 'warn' }: { text: string; tone?: 'warn' | 'danger' }) {
  return (
    <View style={[s.notice, tone === 'danger' ? s.noticeDanger : s.noticeWarn]}>
      <Text style={[s.noticeText, { color: tone === 'danger' ? C.danger : C.warn }]}>{text}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  btn: {
    minHeight: 52,
    borderRadius: 14,
    paddingHorizontal: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  btnPrimary: { backgroundColor: C.accent },
  btnSecondary: { backgroundColor: C.card, borderWidth: 1, borderColor: C.border },
  btnGhost: { backgroundColor: 'transparent' },
  btnDisabled: { opacity: 0.4 },
  btnPressed: { opacity: 0.8 },
  btnText: { color: C.text, fontSize: 16, fontWeight: '600' },
  btnTextPrimary: { color: C.accentText },
  chip: {
    paddingVertical: 12,
    paddingHorizontal: 18,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: C.border,
    backgroundColor: C.card,
  },
  chipSelected: { backgroundColor: C.accent, borderColor: C.accent },
  chipText: { color: C.text, fontSize: 15, fontWeight: '500' },
  chipTextSelected: { color: C.accentText, fontWeight: '700' },
  notice: { borderRadius: 12, padding: 12, borderWidth: 1 },
  noticeWarn: { backgroundColor: C.warnBg, borderColor: '#5c4a14' },
  noticeDanger: { backgroundColor: C.dangerBg, borderColor: '#5c2323' },
  noticeText: { fontSize: 14, lineHeight: 20 },
});
