import { useQuery } from '@tanstack/react-query';
import { getCompanyMe } from './api';

export type Company = { company_id: string; name: string };

/** The company this contractor login runs, or null for a regular contractor. */
export function useCompany() {
  const { data, isLoading } = useQuery<Company | null>({
    queryKey: ['company-me'],
    queryFn: () =>
      getCompanyMe()
        .then(r => r.data)
        .catch(e => {
          if (e.response?.status === 404) return null;
          throw e;
        }),
    retry: 1,
    staleTime: 1000 * 60 * 30,
  });
  return { company: data ?? null, isLoading };
}

export function isoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function addDays(d: Date, n: number): Date {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}

/** "14:05" from an ISO string carrying its own offset (server sends IST). */
export function hhmm(iso: string | null | undefined): string {
  if (!iso) return '—';
  return iso.slice(11, 16);
}

export function to12h(t: string): string {
  const [h, m] = t.split(':').map(Number);
  const suffix = h >= 12 ? 'PM' : 'AM';
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${suffix}`;
}
