import { useMemo } from 'react';
import debounce from 'lodash/debounce';

export function MadeUpSearch({ onFound }) {
  const look = useMemo(() => debounce(q => fetch('/api/notes?q=' + q).then(r => r.json()).then(onFound), 300), [onFound]);
  return <input type="search" aria-label="Made-up search" onChange={e => look(e.target.value)} />;
}
