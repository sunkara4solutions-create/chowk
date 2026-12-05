import React, { useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, RefreshControl, Alert } from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { getCompanyDashboard, getCompanyAttendance, cancelShift } from '../lib/api';
import { COLORS, SKILL_LABELS } from '../lib/config';
import { isoDate, addDays, hhmm, to12h } from '../lib/useCompany';
import type { CompanyDashboard as Dashboard, AttendanceRow, ShiftSummary } from '../lib/types';

const DAYS = [
  { label: 'Yesterday', offset: -1 },
  { label: 'Today', offset: 0 },
  { label: 'Tomorrow', offset: 1 },
];

export default function CompanyDashboard() {
  const qc = useQueryClient();
  const [offset, setOffset] = useState(0);
  const date = isoDate(addDays(new Date(), offset));

  const { data, refetch, isRefetching, isLoading } = useQuery<Dashboard>({
    queryKey: ['company-dashboard', date],
    queryFn: () => getCompanyDashboard(date).then(r => r.data),
    refetchInterval: offset === 0 ? 20_000 : false,
    staleTime: 0,
  });
  const { data: attendance = [] } = useQuery<AttendanceRow[]>({
    queryKey: ['company-attendance', date],
    queryFn: () => getCompanyAttendance(date).then(r => r.data),
    refetchInterval: offset === 0 ? 20_000 : false,
    staleTime: 0,
  });

  const cancelMut = useMutation({
    mutationFn: (id: string) => cancelShift(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['company-dashboard'] }),
    onError: (e: any) => Alert.alert('Error', e.response?.data?.detail ?? 'Could not cancel'),
  });

  const confirmCancel = (s: ShiftSummary) =>
    Alert.alert('Cancel shift?', `${s.shift_name} on ${s.shift_date}. Contractors and assigned workers will be notified.`, [
      { text: 'Keep', style: 'cancel' },
      { text: 'Cancel shift', style: 'destructive', onPress: () => cancelMut.mutate(s.demand_id) },
    ]);

  const t = data?.totals;

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={{ paddingBottom: 32 }}
      refreshControl={<RefreshControl refreshing={isRefetching} onRefresh={() => { refetch(); qc.invalidateQueries({ queryKey: ['company-attendance'] }); }} colors={[COLORS.primary]} />}
    >
      <View style={styles.header}>
        <Text style={styles.company}>{data?.company ?? 'Company'}</Text>
        <View style={styles.dayRow}>
          {DAYS.map(d => (
            <TouchableOpacity key={d.offset} style={[styles.dayChip, offset === d.offset && styles.dayChipActive]} onPress={() => setOffset(d.offset)}>
              <Text style={[styles.dayText, offset === d.offset && styles.dayTextActive]}>{d.label}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </View>

      <View style={styles.statsRow}>
        <Stat label="Needed" value={t?.required ?? 0} color={COLORS.secondary} />
        <Stat label="Allocated" value={t?.allocated ?? 0} color={COLORS.warning} />
        <Stat label="Assigned" value={t?.assigned ?? 0} color={COLORS.primary} />
        <Stat label="Present" value={t?.present ?? 0} color={COLORS.success} />
      </View>

      <View style={styles.actionsRow}>
        <Action icon="add-circle-outline" label="Plan shifts" onPress={() => router.push('/(contractor)/plan')} />
        <Action icon="qr-code-outline" label="Scan gate" onPress={() => router.push('/(contractor)/scan')} />
        <Action icon="document-text-outline" label="Hours report" onPress={() => router.push('/(contractor)/company-report')} />
      </View>

      <Text style={styles.section}>Shifts</Text>
      {isLoading ? <Text style={styles.empty}>Loading…</Text> : null}
      {!isLoading && (data?.shifts.length ?? 0) === 0 && (
        <View style={styles.emptyBox}>
          <Text style={styles.empty}>No shifts planned for this day.</Text>
          <TouchableOpacity style={styles.primaryBtn} onPress={() => router.push({ pathname: '/(contractor)/plan', params: { date } })}>
            <Text style={styles.primaryBtnText}>Plan shifts</Text>
          </TouchableOpacity>
        </View>
      )}
      {data?.shifts.map(s => (
        <View key={s.demand_id} style={[styles.card, s.status === 'cancelled' && { opacity: 0.5 }]}>
          <View style={styles.cardHead}>
            <View style={{ flex: 1 }}>
              <Text style={styles.shiftName}>{s.shift_name} {s.status === 'cancelled' ? '· CANCELLED' : ''}</Text>
              <Text style={styles.meta}>
                {to12h(s.start_time)} – {to12h(s.end_time)} · {SKILL_LABELS[s.skill as keyof typeof SKILL_LABELS] ?? s.skill}
              </Text>
            </View>
            {s.status === 'open' && (
              <View style={{ flexDirection: 'row', gap: 14 }}>
                <TouchableOpacity onPress={() => router.push({ pathname: '/(contractor)/plan', params: { edit: s.demand_id, date: s.shift_date } })}>
                  <Ionicons name="create-outline" size={20} color={COLORS.textSecondary} />
                </TouchableOpacity>
                <TouchableOpacity onPress={() => confirmCancel(s)}>
                  <Ionicons name="close-circle-outline" size={20} color="#E74C3C" />
                </TouchableOpacity>
              </View>
            )}
          </View>
          <Progress label="Assigned" value={s.assigned} total={s.required_count} color={COLORS.primary} />
          <Progress label="Present" value={s.present} total={s.required_count} color={COLORS.success} />
          {s.allocations.filter(a => a.count > 0).map(a => (
            <View key={a.allocation_id} style={styles.allocRow}>
              <Text style={styles.allocName} numberOfLines={1}>{a.contractor_name}</Text>
              <Text style={styles.allocNums}>
                {a.assigned}/{a.count} assigned · {a.present} in
              </Text>
            </View>
          ))}
          {s.allocated < s.required_count && s.status === 'open' && (
            <Text style={styles.warn}>Only {s.allocated} of {s.required_count} allocated to contractors</Text>
          )}
        </View>
      ))}

      <Text style={styles.section}>At the gate ({attendance.length})</Text>
      {attendance.length === 0 && <Text style={styles.empty}>No scans yet.</Text>}
      {attendance.map(a => (
        <View key={a.attendance_id} style={styles.attRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.attName}>{a.worker_name}{!a.rostered ? '  ⚠︎ not on roster' : ''}</Text>
            <Text style={styles.meta}>{a.contractor_name ?? 'No contractor'}{a.shift_name ? ` · ${a.shift_name}` : ''}</Text>
          </View>
          <View style={{ alignItems: 'flex-end' }}>
            <Text style={styles.attTime}>In {hhmm(a.check_in_at)}{a.check_out_at ? ` · Out ${hhmm(a.check_out_at)}` : ''}</Text>
            <Text style={[styles.meta, { color: a.check_out_at ? COLORS.textSecondary : COLORS.success }]}>
              {a.hours != null ? `${a.hours} h` : 'On site'}
            </Text>
          </View>
        </View>
      ))}
    </ScrollView>
  );
}

function Stat({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <View style={[styles.stat, { borderTopColor: color }]}>
      <Text style={[styles.statValue, { color }]}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

function Action({ icon, label, onPress }: { icon: any; label: string; onPress: () => void }) {
  return (
    <TouchableOpacity style={styles.action} onPress={onPress} activeOpacity={0.8}>
      <Ionicons name={icon} size={22} color={COLORS.primary} />
      <Text style={styles.actionText}>{label}</Text>
    </TouchableOpacity>
  );
}

function Progress({ label, value, total, color }: { label: string; value: number; total: number; color: string }) {
  const pct = total > 0 ? Math.min(100, (value / total) * 100) : 0;
  return (
    <View style={styles.progRow}>
      <Text style={styles.progLabel}>{label} {value}/{total}</Text>
      <View style={styles.progBar}>
        <View style={[styles.progFill, { width: `${pct}%` as any, backgroundColor: color }]} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  header: { backgroundColor: COLORS.secondary, padding: 16 },
  company: { fontSize: 20, fontWeight: '800', color: '#fff', marginBottom: 10 },
  dayRow: { flexDirection: 'row', gap: 8 },
  dayChip: { paddingHorizontal: 14, paddingVertical: 6, borderRadius: 16, backgroundColor: 'rgba(255,255,255,0.12)' },
  dayChipActive: { backgroundColor: COLORS.primary },
  dayText: { color: 'rgba(255,255,255,0.75)', fontWeight: '600', fontSize: 13 },
  dayTextActive: { color: '#fff' },
  statsRow: { flexDirection: 'row', gap: 8, padding: 16, paddingBottom: 8 },
  stat: { flex: 1, backgroundColor: COLORS.card, borderRadius: 10, padding: 10, borderTopWidth: 3, elevation: 2 },
  statValue: { fontSize: 20, fontWeight: '800' },
  statLabel: { fontSize: 11, color: COLORS.textSecondary, marginTop: 2 },
  actionsRow: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, marginBottom: 4 },
  action: { flex: 1, backgroundColor: COLORS.card, borderRadius: 10, paddingVertical: 12, alignItems: 'center', gap: 4, borderWidth: 1, borderColor: COLORS.border },
  actionText: { fontSize: 12, fontWeight: '700', color: COLORS.textPrimary },
  section: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, marginHorizontal: 16, marginTop: 16, marginBottom: 8, textTransform: 'uppercase', letterSpacing: 0.5 },
  card: { backgroundColor: COLORS.card, borderRadius: 12, padding: 14, marginHorizontal: 16, marginBottom: 10, elevation: 2 },
  cardHead: { flexDirection: 'row', alignItems: 'flex-start', marginBottom: 8 },
  shiftName: { fontSize: 16, fontWeight: '800', color: COLORS.textPrimary },
  meta: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  progRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 6 },
  progLabel: { fontSize: 12, color: COLORS.textSecondary, width: 96 },
  progBar: { flex: 1, height: 6, backgroundColor: COLORS.border, borderRadius: 3 },
  progFill: { height: 6, borderRadius: 3 },
  allocRow: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: COLORS.border },
  allocName: { fontSize: 13, fontWeight: '600', color: COLORS.textPrimary, flex: 1, marginRight: 8 },
  allocNums: { fontSize: 12, color: COLORS.textSecondary },
  warn: { marginTop: 8, fontSize: 12, color: COLORS.warning, fontWeight: '600' },
  attRow: { flexDirection: 'row', backgroundColor: COLORS.card, marginHorizontal: 16, marginBottom: 6, borderRadius: 10, padding: 12 },
  attName: { fontSize: 14, fontWeight: '700', color: COLORS.textPrimary },
  attTime: { fontSize: 13, fontWeight: '600', color: COLORS.textPrimary },
  emptyBox: { alignItems: 'center', paddingVertical: 12 },
  empty: { fontSize: 14, color: COLORS.textSecondary, marginHorizontal: 16, marginBottom: 10 },
  primaryBtn: { backgroundColor: COLORS.primary, borderRadius: 10, paddingHorizontal: 20, paddingVertical: 10 },
  primaryBtnText: { color: '#fff', fontWeight: '700' },
});
