export function MadeUpTable({ cols, rows }) {
  return (
    <table className="items">
      <thead><tr>{cols.map(c => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>
        {rows.map(r => <tr key={r.id}>{cols.map(c => <td key={c}>{r[c]}</td>)}</tr>)}
      </tbody>
    </table>
  );
}
