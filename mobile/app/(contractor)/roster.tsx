import React, { useState } from 'react';
import { View, Text, StyleSheet, FlatList, TextInput, TouchableOpacity, Alert, Linking } from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Ionicons } from '@expo/vector-icons';
import { getRoster, addToRoster, removeFromRoster, getRosterCardsLink } from '../../lib/api';
import { COLORS } from '../../lib/config';
import type { RosterWorker } from '../../lib/types';

export default function RosterScreen() {
  const qc = useQueryClient();
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');

  const { data: crew = [], isLoading } = useQuery<RosterWorker[]>({
    queryKey: ['roster'],
    queryFn: () => getRoster().then(r => r.data),
  });

  const addMut = useMutation({
    mutationFn: () => addToRoster({ name: name.trim(), phone: phone.trim() }),
    onSuccess: () => { setName(''); setPhone(''); qc.invalidateQueries({ queryKey: ['roster'] }); },
    onError: (e: any) => Alert.alert('Could not add', e.response?.data?.detail ?? 'Check the phone number'),
  });

  const removeMut = useMutation({
    mutationFn: (id: string) => removeFromRoster(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['roster'] }),
  });

  const printCards = async () => {
    try {
      const { url } = (await getRosterCardsLink()).data;
      await Linking.openURL(url);
    } catch {
      Alert.alert('Error', 'Could not open the gate pass page.');
    }
  };

  return (
    <View style={styles.container}>
      <View style={styles.form}>
        <Text style={styles.title}>Add a worker to your crew</Text>
        <TextInput style={styles.input} value={name} onChangeText={setName} placeholder="Worker name" />
        <TextInput style={styles.input} value={phone} onChangeText={setPhone} placeholder="Phone number" keyboardType="phone-pad" />
        <TouchableOpacity
          style={[styles.addBtn, (!name.trim() || !phone.trim()) && { opacity: 0.5 }]}
          disabled={!name.trim() || !phone.trim() || addMut.isPending}
          onPress={() => addMut.mutate()}
        >
          <Text style={styles.addText}>{addMut.isPending ? 'Adding…' : 'Add worker'}</Text>
        </TouchableOpacity>
        <Text style={styles.hint}>Workers don’t need the Chowk app — print their QR gate pass below.</Text>
      </View>

      <TouchableOpacity style={styles.printBtn} onPress={printCards}>
        <Ionicons name="print-outline" size={18} color={COLORS.primary} />
        <Text style={styles.printText}>Print QR gate passes ({crew.length})</Text>
      </TouchableOpacity>

      <FlatList
        data={crew}
        keyExtractor={w => w.worker_id}
        contentContainerStyle={{ padding: 16, paddingTop: 4 }}
        ListEmptyComponent={<Text style={styles.empty}>{isLoading ? 'Loading…' : 'No workers in your crew yet.'}</Text>}
        renderItem={({ item }) => (
          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <Text style={styles.name}>{item.name}</Text>
              <Text style={styles.meta}>{item.phone} · {item.has_app ? 'Has app' : 'Printed pass'}</Text>
            </View>
            <TouchableOpacity
              onPress={() => Alert.alert('Remove from crew?', item.name, [
                { text: 'Keep', style: 'cancel' },
                { text: 'Remove', style: 'destructive', onPress: () => removeMut.mutate(item.worker_id) },
              ])}
            >
              <Ionicons name="trash-outline" size={18} color="#E74C3C" />
            </TouchableOpacity>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  form: { backgroundColor: COLORS.card, margin: 16, marginBottom: 8, borderRadius: 12, padding: 14, elevation: 2 },
  title: { fontSize: 15, fontWeight: '800', color: COLORS.textPrimary, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15, marginTop: 8 },
  addBtn: { backgroundColor: COLORS.primary, borderRadius: 10, paddingVertical: 12, alignItems: 'center', marginTop: 10 },
  addText: { color: '#fff', fontWeight: '700' },
  hint: { fontSize: 12, color: COLORS.textSecondary, marginTop: 8 },
  printBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, marginHorizontal: 16, padding: 12, borderRadius: 10, borderWidth: 1, borderColor: COLORS.primary + '60', backgroundColor: COLORS.primary + '10' },
  printText: { color: COLORS.primary, fontWeight: '700' },
  row: { flexDirection: 'row', alignItems: 'center', backgroundColor: COLORS.card, borderRadius: 10, padding: 12, marginBottom: 6 },
  name: { fontSize: 14, fontWeight: '700', color: COLORS.textPrimary },
  meta: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  empty: { textAlign: 'center', color: COLORS.textSecondary, marginTop: 24 },
});
