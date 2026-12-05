export function MadeUpSales() {
  return (
    <table id="sales">
      <thead><tr><th>Item</th><th style={{ textAlign: 'right' }}>Total</th></tr></thead>
      <tbody>
        <tr><td>Made-up item 1</td><td style={{ textAlign: 'right' }}>1,204.50</td></tr>
        <tr><td>Made-up item 2</td><td style={{textAlign:"end"}}>87.00</td></tr>
      </tbody>
    </table>
  );
}
