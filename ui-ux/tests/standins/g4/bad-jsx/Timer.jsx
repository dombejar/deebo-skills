export function Timer({ left }) {
  return (
    <div className="panel">
      <b className="priceTag">$4</b>
      <output className="countdown text-xl">{left}</output>
    </div>
  );
}
