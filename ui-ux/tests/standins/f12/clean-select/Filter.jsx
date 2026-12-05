import { useRouter } from 'next/router';

export function MadeUpFilter() {
  const router = useRouter();
  return (
    <select aria-label="Made-up filter" onChange={e => router.push('?filter=' + e.target.value)}>
      <option>All</option><option>Open</option>
    </select>
  );
}
