import { useState } from 'react';
import debounce from 'lodash/debounce';

export function MadeUpSearch() {
  const [found, setFound] = useState([]);
  const look = debounce(q => fetch('/api/notes?q=' + q).then(r => r.json()).then(setFound), 50);
  return <input type="search" aria-label="Made-up search" onChange={e => look(e.target.value)} />;
}
