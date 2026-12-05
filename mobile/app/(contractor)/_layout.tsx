import { Tabs } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { COLORS } from '../../lib/config';
import { useCompany } from '../../lib/useCompany';

export default function ContractorLayout() {
  const insets = useSafeAreaInsets();
  const { company } = useCompany();
  // Company accounts plan shifts and scan the gate; regular contractors keep the job tabs.
  const contractorOnly = company ? { href: null } : {};
  const companyOnly = company ? {} : { href: null };
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: COLORS.primary,
        tabBarInactiveTintColor: COLORS.textSecondary,
        tabBarStyle: { backgroundColor: COLORS.card, borderTopColor: COLORS.border, height: 56 + insets.bottom, paddingBottom: insets.bottom || 8 },
        tabBarLabelStyle: { fontSize: 11, fontWeight: '600' },
        headerStyle: { backgroundColor: COLORS.background },
        headerShadowVisible: false,
        headerTitleStyle: { fontWeight: '700', color: COLORS.textPrimary },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: company ? 'Shifts' : 'Dashboard',
          tabBarIcon: ({ color, size }) => <Ionicons name="grid-outline" size={size} color={color} />,
          headerTitle: company ? 'Shift Dashboard' : 'My Jobs',
        }}
      />
      <Tabs.Screen
        name="post-job"
        options={{
          ...contractorOnly,
          title: 'Post Job',
          tabBarIcon: ({ color, size }) => <Ionicons name="add-circle-outline" size={size} color={color} />,
          headerTitle: 'Post a Job',
        }}
      />
      <Tabs.Screen
        name="workers"
        options={{
          ...contractorOnly,
          title: 'Workers',
          tabBarIcon: ({ color, size }) => <Ionicons name="people-outline" size={size} color={color} />,
          headerTitle: 'Find Workers',
        }}
      />
      <Tabs.Screen
        name="hire"
        options={{
          ...contractorOnly,
          title: 'Small Jobs',
          tabBarIcon: ({ color, size }) => <Ionicons name="hammer-outline" size={size} color={color} />,
          headerTitle: 'Post Small Jobs',
        }}
      />
      <Tabs.Screen
        name="plan"
        options={{
          ...companyOnly,
          title: 'Plan',
          tabBarIcon: ({ color, size }) => <Ionicons name="calendar-outline" size={size} color={color} />,
          headerTitle: 'Plan Shifts',
        }}
      />
      <Tabs.Screen
        name="scan"
        options={{
          ...companyOnly,
          title: 'Scan',
          tabBarIcon: ({ color, size }) => <Ionicons name="qr-code-outline" size={size} color={color} />,
          headerTitle: 'Gate Attendance',
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'Profile',
          tabBarIcon: ({ color, size }) => <Ionicons name="person-outline" size={size} color={color} />,
          headerTitle: 'My Profile',
        }}
      />
      <Tabs.Screen name="job/[id]" options={{ href: null }} />
      <Tabs.Screen name="company-report" options={{ href: null, headerTitle: 'Hours Report' }} />
      <Tabs.Screen name="roster" options={{ href: null, headerTitle: 'My Crew' }} />
      <Tabs.Screen name="post-individual-job" options={{ href: null, headerTitle: 'Post a Small Job' }} />
      <Tabs.Screen name="individual-job/[id]" options={{ href: null, headerTitle: 'Job Details' }} />
    </Tabs>
  );
}
