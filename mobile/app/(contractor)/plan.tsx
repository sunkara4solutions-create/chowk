import React, { useEffect, useMemo, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TextInput, TouchableOpacity, Alert, ActivityIndicator,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import {
  getCompanyContractors, linkCompanyContractor, unlinkCompanyContractor, createShift,
  updateShiftAllocations, copyShifts, getCompanyDashboard,
} from '../../lib/api';
import { COLORS, SKILLS, SKILL_LABELS } from '../../lib/config';
import { isoDate, addDays } from '../../lib/useCompany';
import type { CompanyContractor, CompanyDashboard } from '../../lib/types';

const SHIFT_PRESETS = [
  { name: 'Shift A', start: '06:00', end: '14:00' },
  { name: 'Shift B', start: '14:00', end: '22:00' },
  { name: 'Shift C', start: '22:00', end: '06:00' },
  { name: 'General', start: '09:00', end: '18:00' },
];

const TIME_RE = /^([01]?\d|2[0-3]):[0-5]\d$/;

export default function PlanShiftsScreen() {
  const qc = useQueryClient();
  const params = useLocalSearchParams<{ date?: string; edit?: string }>();
  const editId = params.edit;

  const dateOptions = useMemo(() => [0, 1, 2].map(n => {
    const d = addDays(new Date(), n);
    return { iso: isoDate(d), label: n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric' }) };
  }), []);

  const [date, setDate] = useState(params.date ?? dateOptions[1].iso);
  const [shiftName, setShiftName] = useState('Shift A');
  const [start, setStart] = useState('06:00');
  const [end, setEnd] = useState('14:00');
  const [skill, setSkill] = useState<string>('helper');
  const [required, setRequired] = useState('');
  const [rate, setRate] = useState('');
  const [location, setLocation] = useState('');
  const [notes, setNotes] = useState('');
  const [alloc, setAlloc] = useState<Record<string, string>>({});
  const [newPhone, setNewPhone] = useState('');

  const { data: contractors = [], isLoading: loadingContractors } = useQuery<CompanyContractor[]>({
    queryKey: ['company-contractors'],
    queryFn: () => getCompanyContractors().then(r => r.data),
  });

  // Prefill: when editing, load that shift; otherwise reuse the last location/rate the company used.
  const { data: dayData } = useQuery<CompanyDashboard>({
    queryKey: ['company-dashboard', date],
    queryFn: () => getCompanyDashboard(date).then(r => r.data),
  });
  const editing = editId ? dayData?.shifts.find(s => s.demand_id === editId) : undefined;

  useEffect(() => {
    if (!editing) return;
    setShiftName(editing.shift_name);
    setStart(editing.start_time);
    setEnd(editing.end_time);
    setSkill(editing.skill);
    setRequired(String(editing.required_count));
    setRate(String(editing.rate));
    setLocation(editing.location);
    setAlloc(Object.fromEntries(editing.allocations.map(a => [a.contractor_id, String(a.count)])));
  }, [editing?.demand_id]);

  useEffect(() => {
    if (editId || location) return;
    const last = dayData?.shifts[dayData.shifts.length - 1];
    if (last) { setLocation(last.location); setRate(String(last.rate)); }
  }, [dayData]);

  const allocated = Object.values(alloc).reduce((s, v) => s + (parseInt(v, 10) || 0), 0);
  const requiredNum = parseInt(required, 10) || 0;

  const splitEvenly = () => {
    if (!requiredNum || contractors.length === 0) return;
    const base = Math.floor(requiredNum / contractors.length);
    let extra = requiredNum % contractors.length;
    setAlloc(Object.fromEntries(contractors.map(c => [c.contractor_id, String(base + (extra-- > 0 ? 1 : 0))])));
  };

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['company-dashboard'] });
  };

  const linkMut = useMutation({
    mutationFn: () => linkCompanyContractor(newPhone.trim()),
    onSuccess: () => { setNewPhone(''); qc.invalidateQueries({ queryKey: ['company-contractors'] }); },
    onError: (e: any) => Alert.alert('Could not add', e.response?.data?.detail ?? 'Try again'),
  });

  const unlinkMut = useMutation({
    mutationFn: (id: string) => unlinkCompanyContractor(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['company-contractors'] }),
  });

  const allocationList = () =>
    contractors.map(c => ({ contractor_id: c.contractor_id, count: parseInt(alloc[c.contractor_id] ?? '0', 10) || 0 }));

  const saveMut = useMutation({
    mutationFn: () => {
      if (editing) {
        return updateShiftAllocations(editing.demand_id, allocationList());
      }
      return createShift({
        shift_date: date,
        shift_name: shiftName.trim(),
        start_time: start,
        end_time: end,
        skill,
        required_count: requiredNum,
        rate: parseInt(rate, 10) || 0,
        location: location.trim(),
        notes: notes.trim() || undefined,
        allocations: allocationList().filter(a => a.count > 0),
      });
    },
    onSuccess: () => {
      invalidate();
      Alert.alert(editing ? 'Shift updated' : 'Shift planned', 'Contractors have been notified.');
      router.replace('/(contractor)');
    },
    onError: (e: any) => Alert.alert('Error', e.response?.data?.detail ?? 'Could not save'),
  });

  const copyMut = useMutation({
    mutationFn: () => copyShifts(isoDate(addDays(new Date(date + 'T00:00:00'), -1)), date),
    onSuccess: (r) => {
      invalidate();
      Alert.alert('Plan copied', `${r.data.length} shift(s) copied from the previous day. Contractors notified.`);
      router.replace('/(contractor)');
    },
    onError: (e: any) => Alert.alert('Could not copy', e.response?.data?.detail ?? 'Try again'),
  });

  const submit = () => {
    if (!editing) {
      if (!shiftName.trim()) return Alert.alert('Missing', 'Enter a shift name');
      if (!TIME_RE.test(start) || !TIME_RE.test(end)) return Alert.alert('Time', 'Use 24-hour time like 06:00 or 22:00');
      if (!requiredNum) return Alert.alert('Missing', 'How many workers do you need?');
      if (!location.trim()) return Alert.alert('Missing', 'Enter the reporting location / gate');
    }
    if (allocated === 0 && !editing) {
      return Alert.alert('No contractors', 'Allocate workers to at least one contractor so they get notified.');
    }
    saveMut.mutate();
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ padding: 16, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      {!editing && (
        <>
          <Label text="Date" />
          <View style={styles.chips}>
            {dateOptions.map(d => (
              <Chip key={d.iso} label={d.label} active={date === d.iso} onPress={() => setDate(d.iso)} />
            ))}
          </View>

          {dayData && dayData.shifts.filter(s => s.status === 'open').length === 0 && (
            <TouchableOpacity style={styles.copyBtn} onPress={() => copyMut.mutate()} disabled={copyMut.isPending}>
              <Ionicons name="copy-outline" size={16} color={COLORS.primary} />
              <Text style={styles.copyText}>Same as previous day — copy its plan</Text>
            </TouchableOpacity>
          )}

          <Label text="Shift" />
          <View style={styles.chips}>
            {SHIFT_PRESETS.map(p => (
              <Chip key={p.name} label={p.name} active={shiftName === p.name}
                onPress={() => { setShiftName(p.name); setStart(p.start); setEnd(p.end); }} />
            ))}
          </View>
          <TextInput style={styles.input} value={shiftName} onChangeText={setShiftName} placeholder="Shift name" />
          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <Label text="Start (24h)" />
              <TextInput style={styles.input} value={start} onChangeText={setStart} placeholder="06:00" keyboardType="numbers-and-punctuation" />
            </View>
            <View style={{ flex: 1 }}>
              <Label text="End (24h)" />
              <TextInput style={styles.input} value={end} onChangeText={setEnd} placeholder="14:00" keyboardType="numbers-and-punctuation" />
            </View>
          </View>

          <Label text="Work type" />
          <View style={styles.chips}>
            {SKILLS.map(s => (
              <Chip key={s} label={SKILL_LABELS[s]} active={skill === s} onPress={() => setSkill(s)} />
            ))}
          </View>

          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <Label text="Workers needed" />
              <TextInput style={styles.input} value={required} onChangeText={setRequired} keyboardType="number-pad" placeholder="40" />
            </View>
            <View style={{ flex: 1 }}>
              <Label text="Rate ₹/day" />
              <TextInput style={styles.input} value={rate} onChangeText={setRate} keyboardType="number-pad" placeholder="600" />
            </View>
          </View>

          <Label text="Reporting location / gate" />
          <TextInput style={styles.input} value={location} onChangeText={setLocation} placeholder="Plant gate 2" />
          <Label text="Notes (optional)" />
          <TextInput style={styles.input} value={notes} onChangeText={setNotes} placeholder="Bring ID, safety shoes…" />
        </>
      )}

      {editing && (
        <View style={styles.editHead}>
          <Text style={styles.editTitle}>{editing.shift_name} · {editing.shift_date}</Text>
          <Text style={styles.editSub}>{editing.start_time}–{editing.end_time} · {editing.required_count} needed</Text>
        </View>
      )}

      <View style={styles.allocHead}>
        <Text style={styles.sectionTitle}>Split between contractors</Text>
        {!editing && contractors.length > 0 && (
          <TouchableOpacity onPress={splitEvenly}><Text style={styles.link}>Split evenly</Text></TouchableOpacity>
        )}
      </View>
      {loadingContractors && <ActivityIndicator color={COLORS.primary} />}
      {contractors.map(c => (
        <View key={c.contractor_id} style={styles.allocRow}>
          <TouchableOpacity
            style={{ flex: 1 }}
            onLongPress={() => Alert.alert('Remove contractor?', c.name, [
              { text: 'Keep', style: 'cancel' },
              { text: 'Remove', style: 'destructive', onPress: () => unlinkMut.mutate(c.contractor_id) },
            ])}
          >
            <Text style={styles.allocName}>{c.name}</Text>
            <Text style={styles.allocPhone}>{c.phone}</Text>
          </TouchableOpacity>
          <TextInput
            style={styles.countInput}
            value={alloc[c.contractor_id] ?? ''}
            onChangeText={v => setAlloc(a => ({ ...a, [c.contractor_id]: v.replace(/\D/g, '') }))}
            keyboardType="number-pad"
            placeholder="0"
          />
        </View>
      ))}
      <Text style={[styles.allocTotal, allocated !== (editing?.required_count ?? requiredNum) && { color: COLORS.warning }]}>
        Allocated {allocated} of {editing?.required_count ?? requiredNum}
      </Text>

      <View style={styles.addRow}>
        <TextInput style={[styles.input, { flex: 1, marginBottom: 0 }]} value={newPhone} onChangeText={setNewPhone}
          placeholder="Add contractor by phone" keyboardType="phone-pad" />
        <TouchableOpacity style={styles.addBtn} onPress={() => newPhone.trim() && linkMut.mutate()} disabled={linkMut.isPending}>
          <Ionicons name="person-add-outline" size={18} color="#fff" />
        </TouchableOpacity>
      </View>
      <Text style={styles.hint}>Contractors must have a Chowk contractor account. Long-press a contractor to remove.</Text>

      <TouchableOpacity style={[styles.submit, saveMut.isPending && { opacity: 0.6 }]} onPress={submit} disabled={saveMut.isPending}>
        <Text style={styles.submitText}>{saveMut.isPending ? 'Saving…' : editing ? 'Update split & notify' : 'Plan shift & notify contractors'}</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

function Label({ text }: { text: string }) {
  return <Text style={styles.label}>{text}</Text>;
}

function Chip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <TouchableOpacity style={[styles.chip, active && styles.chipActive]} onPress={onPress}>
      <Text style={[styles.chipText, active && styles.chipTextActive]}>{label}</Text>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  label: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, marginTop: 12, marginBottom: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: COLORS.border, backgroundColor: COLORS.card },
  chipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  chipText: { fontSize: 13, color: COLORS.textPrimary, fontWeight: '600' },
  chipTextActive: { color: '#fff' },
  input: { backgroundColor: COLORS.card, borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15, marginTop: 8 },
  row: { flexDirection: 'row', gap: 10 },
  copyBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 12, padding: 10, borderRadius: 10, borderWidth: 1, borderColor: COLORS.primary + '60', backgroundColor: COLORS.primary + '10' },
  copyText: { color: COLORS.primary, fontWeight: '700', fontSize: 13 },
  editHead: { backgroundColor: COLORS.card, borderRadius: 12, padding: 14 },
  editTitle: { fontSize: 16, fontWeight: '800', color: COLORS.textPrimary },
  editSub: { fontSize: 13, color: COLORS.textSecondary, marginTop: 2 },
  allocHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 20, marginBottom: 8 },
  sectionTitle: { fontSize: 15, fontWeight: '800', color: COLORS.textPrimary },
  link: { color: COLORS.primary, fontWeight: '700' },
  allocRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: COLORS.card, borderRadius: 10, padding: 12, marginBottom: 6 },
  allocName: { fontSize: 14, fontWeight: '700', color: COLORS.textPrimary },
  allocPhone: { fontSize: 12, color: COLORS.textSecondary },
  countInput: { width: 64, textAlign: 'center', borderWidth: 1, borderColor: COLORS.border, borderRadius: 8, paddingVertical: 8, fontSize: 16, fontWeight: '700' },
  allocTotal: { fontSize: 13, fontWeight: '700', color: COLORS.success, marginTop: 4 },
  addRow: { flexDirection: 'row', gap: 8, marginTop: 12, alignItems: 'center' },
  addBtn: { backgroundColor: COLORS.secondary, borderRadius: 10, padding: 12 },
  hint: { fontSize: 12, color: COLORS.textSecondary, marginTop: 6 },
  submit: { backgroundColor: COLORS.primary, borderRadius: 12, paddingVertical: 15, alignItems: 'center', marginTop: 24 },
  submitText: { color: '#fff', fontWeight: '800', fontSize: 16 },
});
