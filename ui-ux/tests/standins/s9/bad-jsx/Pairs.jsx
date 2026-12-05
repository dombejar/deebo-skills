export function MadeUpPairs({ rows }) {
  return (
    <table className="pairs">
      <thead><tr><th>Item</th><th>Count</th></tr></thead>
      <tbody>
        {rows.map(r => <tr key={r.id}><td>{r.name}</td><td>{r.count}</td></tr>)}
      </tbody>
    </table>
  );
}
