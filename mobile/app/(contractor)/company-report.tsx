import React, { useMemo, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Linking, Alert, ActivityIndicator } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { Ionicons } from '@expo/vector-icons';
import { getAttendanceReport, getAttendanceExportLink } from '../../lib/api';
import { COLORS } from '../../lib/config';
import { isoDate, addDays } from '../../lib/useCompany';

type Report = {
  start: string;
  end: string;
  worker_days: number;
  total_hours: number;
  contractors: { contractor_name: string; worker_days: number; total_hours: number; open: number }[];
};

function ranges() {
  const today = new Date();
  const monday = addDays(today, -((today.getDay() + 6) % 7));
  return [
    { key: 'today', label: 'Today', start: today, end: today },
    { key: 'yesterday', label: 'Yesterday', start: addDays(today, -1), end: addDays(today, -1) },
    { key: 'week', label: 'This week', start: monday, end: today },
    { key: 'lastweek', label: 'Last week', start: addDays(monday, -7), end: addDays(monday, -1) },
    { key: 'month', label: 'This month', start: new Date(today.getFullYear(), today.getMonth(), 1), end: today },
  ].map(r => ({ ...r, start: isoDate(r.start), end: isoDate(r.end) }));
}

export default function CompanyReportScreen() {
  const options = useMemo(ranges, []);
  const [key, setKey] = useState('week');
  const range = options.find(o => o.key === key)!;
  const [exporting, setExporting] = useState(false);

  const { data, isLoading } = useQuery<Report>({
    queryKey: ['company-report', range.start, range.end],
    queryFn: () => getAttendanceReport(range.start, range.end).then(r => r.data),
    staleTime: 0,
  });

  const exportCsv = async () => {
    setExporting(true);
    try {
      const { url } = (await getAttendanceExportLink(range.start, range.end)).data;
      await Linking.openURL(url);
    } catch {
      Alert.alert('Export failed', 'Please try again.');
    } finally {
      setExporting(false);
    }
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
      <View style={styles.chips}>
        {options.map(o => (
          <TouchableOpacity key={o.key} style={[styles.chip, key === o.key && styles.chipActive]} onPress={() => setKey(o.key)}>
            <Text style={[styles.chipText, key === o.key && styles.chipTextActive]}>{o.label}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <Text style={styles.range}>{range.start} → {range.end}</Text>

      {isLoading ? <ActivityIndicator color={COLORS.primary} style={{ marginTop: 24 }} /> : (
        <>
          <View style={styles.totals}>
            <View style={styles.total}><Text style={styles.totalValue}>{data?.worker_days ?? 0}</Text><Text style={styles.totalLabel}>Worker-days</Text></View>
            <View style={styles.total}><Text style={styles.totalValue}>{data?.total_hours ?? 0}</Text><Text style={styles.totalLabel}>Hours worked</Text></View>
          </View>

          <Text style={styles.section}>By contractor</Text>
          {(data?.contractors ?? []).length === 0 && <Text style={styles.empty}>No attendance in this period.</Text>}
          {data?.contractors.map(c => (
            <View key={c.contractor_name} style={styles.row}>
              <Text style={styles.name}>{c.contractor_name}</Text>
              <View style={{ alignItems: 'flex-end' }}>
                <Text style={styles.nums}>{c.worker_days} days · {c.total_hours} h</Text>
                {c.open > 0 && <Text style={styles.open}>{c.open} without check-out</Text>}
              </View>
            </View>
          ))}
        </>
      )}

      <TouchableOpacity style={styles.exportBtn} onPress={exportCsv} disabled={exporting}>
        <Ionicons name="download-outline" size={18} color="#fff" />
        <Text style={styles.exportText}>{exporting ? 'Preparing…' : 'Download CSV (Excel)'}</Text>
      </TouchableOpacity>
      <Text style={styles.hint}>One row per worker per day: shift, contractor, check-in/out time and hours — ready for payroll and contractor bills.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: COLORS.border, backgroundColor: COLORS.card },
  chipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  chipText: { fontSize: 13, fontWeight: '600', color: COLORS.textPrimary },
  chipTextActive: { color: '#fff' },
  range: { fontSize: 12, color: COLORS.textSecondary, marginTop: 10 },
  totals: { flexDirection: 'row', gap: 10, marginTop: 12 },
  total: { flex: 1, backgroundColor: COLORS.card, borderRadius: 12, padding: 14, elevation: 2 },
  totalValue: { fontSize: 24, fontWeight: '800', color: COLORS.primary },
  totalLabel: { fontSize: 12, color: COLORS.textSecondary },
  section: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, marginTop: 20, marginBottom: 8, textTransform: 'uppercase' },
  row: { flexDirection: 'row', justifyContent: 'space-between', backgroundColor: COLORS.card, borderRadius: 10, padding: 12, marginBottom: 6 },
  name: { fontSize: 14, fontWeight: '700', color: COLORS.textPrimary, flex: 1 },
  nums: { fontSize: 13, color: COLORS.textPrimary, fontWeight: '600' },
  open: { fontSize: 11, color: COLORS.warning, fontWeight: '600' },
  empty: { color: COLORS.textSecondary },
  exportBtn: { flexDirection: 'row', gap: 8, alignItems: 'center', justifyContent: 'center', backgroundColor: COLORS.secondary, borderRadius: 12, paddingVertical: 14, marginTop: 24 },
  exportText: { color: '#fff', fontWeight: '800', fontSize: 15 },
  hint: { fontSize: 12, color: COLORS.textSecondary, marginTop: 8 },
});
