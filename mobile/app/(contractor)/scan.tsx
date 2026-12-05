import React, { useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, Vibration, ScrollView } from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useQueryClient } from '@tanstack/react-query';
import { useIsFocused } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { scanAttendance } from '../../lib/api';
import { COLORS } from '../../lib/config';
import { hhmm } from '../../lib/useCompany';

type Result = {
  kind: 'check_in' | 'check_out' | 'duplicate' | 'error';
  title: string;
  detail: string;
  warn?: string;
};

const RESULT_COLORS: Record<Result['kind'], string> = {
  check_in: COLORS.success,
  check_out: '#2563EB',
  duplicate: COLORS.warning,
  error: '#E74C3C',
};

const COOLDOWN_MS = 2500;

export default function GateScanScreen() {
  const qc = useQueryClient();
  const isFocused = useIsFocused();
  const [permission, requestPermission] = useCameraPermissions();
  const [result, setResult] = useState<Result | null>(null);
  const [recent, setRecent] = useState<Result[]>([]);
  const [manualPhone, setManualPhone] = useState('');
  const busy = useRef(false);
  const lastCode = useRef<{ code: string; at: number }>({ code: '', at: 0 });

  const submit = async (data: { qr?: string; phone?: string }) => {
    if (busy.current) return;
    busy.current = true;
    try {
      const r = (await scanAttendance(data)).data;
      const who = `${r.worker_name}${r.contractor_name ? ` · ${r.contractor_name}` : ''}`;
      const res: Result =
        r.action === 'check_in'
          ? { kind: 'check_in', title: `IN  ${hhmm(r.check_in_at)}`, detail: who, warn: r.rostered ? undefined : 'Not on today’s roster' }
          : r.action === 'check_out'
          ? { kind: 'check_out', title: `OUT  ${hhmm(r.check_out_at)} · ${r.hours} h`, detail: who }
          : { kind: 'duplicate', title: 'Already checked in', detail: `${who} · in at ${hhmm(r.check_in_at)}` };
      Vibration.vibrate(res.kind === 'duplicate' ? [0, 80, 80, 80] : 120);
      show(res);
      qc.invalidateQueries({ queryKey: ['company-dashboard'] });
      qc.invalidateQueries({ queryKey: ['company-attendance'] });
    } catch (e: any) {
      Vibration.vibrate([0, 300]);
      show({ kind: 'error', title: 'Not accepted', detail: e.response?.data?.detail ?? 'Network error — try again' });
    } finally {
      setTimeout(() => { busy.current = false; }, COOLDOWN_MS);
    }
  };

  const show = (r: Result) => {
    setResult(r);
    setRecent(prev => [r, ...prev].slice(0, 8));
  };

  const onScan = ({ data }: { data: string }) => {
    const now = Date.now();
    // The camera fires many times per second for the same code.
    if (data === lastCode.current.code && now - lastCode.current.at < COOLDOWN_MS * 2) return;
    lastCode.current = { code: data, at: now };
    submit({ qr: data });
  };

  if (!permission) return <View style={styles.container} />;

  if (!permission.granted) {
    return (
      <View style={[styles.container, styles.center]}>
        <Ionicons name="camera-outline" size={48} color={COLORS.textSecondary} />
        <Text style={styles.permText}>Camera access is needed to scan worker gate passes.</Text>
        <TouchableOpacity style={styles.permBtn} onPress={requestPermission}>
          <Text style={styles.permBtnText}>Allow camera</Text>
        </TouchableOpacity>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <View style={styles.cameraBox}>
        {isFocused && (
          <CameraView
            style={StyleSheet.absoluteFill}
            facing="back"
            barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
            onBarcodeScanned={onScan}
          />
        )}
        <View style={styles.frame} pointerEvents="none" />
        <Text style={styles.cameraHint}>Point at the worker’s QR — 1st scan = IN, next scan = OUT</Text>
      </View>

      {result && (
        <View style={[styles.result, { backgroundColor: RESULT_COLORS[result.kind] }]}>
          <Text style={styles.resultTitle}>{result.title}</Text>
          <Text style={styles.resultDetail}>{result.detail}</Text>
          {result.warn && <Text style={styles.resultWarn}>⚠︎ {result.warn}</Text>}
        </View>
      )}

      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 16 }} keyboardShouldPersistTaps="handled">
        <View style={styles.manualRow}>
          <TextInput
            style={styles.manualInput}
            value={manualPhone}
            onChangeText={setManualPhone}
            placeholder="No QR? Enter worker phone"
            keyboardType="phone-pad"
          />
          <TouchableOpacity
            style={styles.manualBtn}
            onPress={() => { if (manualPhone.trim()) { submit({ phone: manualPhone.trim() }); setManualPhone(''); } }}
          >
            <Text style={styles.manualBtnText}>Log</Text>
          </TouchableOpacity>
        </View>
        {recent.length > 0 && <Text style={styles.recentTitle}>Recent</Text>}
        {recent.map((r, i) => (
          <View key={i} style={styles.recentRow}>
            <View style={[styles.dot, { backgroundColor: RESULT_COLORS[r.kind] }]} />
            <Text style={styles.recentText} numberOfLines={1}>{r.title} — {r.detail}</Text>
          </View>
        ))}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  center: { alignItems: 'center', justifyContent: 'center', padding: 24 },
  permText: { fontSize: 15, color: COLORS.textSecondary, textAlign: 'center', marginVertical: 16 },
  permBtn: { backgroundColor: COLORS.primary, borderRadius: 10, paddingHorizontal: 20, paddingVertical: 12 },
  permBtnText: { color: '#fff', fontWeight: '700' },
  cameraBox: { height: 320, backgroundColor: '#000', alignItems: 'center', justifyContent: 'center' },
  frame: { width: 220, height: 220, borderWidth: 3, borderColor: '#fff', borderRadius: 16 },
  cameraHint: { position: 'absolute', bottom: 10, color: '#fff', fontSize: 12, fontWeight: '600', backgroundColor: 'rgba(0,0,0,0.5)', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8 },
  result: { padding: 16 },
  resultTitle: { color: '#fff', fontSize: 22, fontWeight: '900' },
  resultDetail: { color: '#fff', fontSize: 15, fontWeight: '600', marginTop: 2 },
  resultWarn: { color: '#fff', fontSize: 13, fontWeight: '700', marginTop: 6 },
  manualRow: { flexDirection: 'row', gap: 8 },
  manualInput: { flex: 1, backgroundColor: COLORS.card, borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15 },
  manualBtn: { backgroundColor: COLORS.secondary, borderRadius: 10, paddingHorizontal: 18, justifyContent: 'center' },
  manualBtnText: { color: '#fff', fontWeight: '700' },
  recentTitle: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, marginTop: 16, marginBottom: 6, textTransform: 'uppercase' },
  recentRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6 },
  dot: { width: 8, height: 8, borderRadius: 4 },
  recentText: { flex: 1, fontSize: 13, color: COLORS.textPrimary },
});
