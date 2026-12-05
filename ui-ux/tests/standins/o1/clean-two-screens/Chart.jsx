export function Chart() {
  // A chart is not an icon: its lines may differ.
  return (
    <svg viewBox="0 0 600 300" width="600" height="300">
      <path d="M0 300 L600 0" stroke="#1d4ed8" strokeWidth={3} />
      <path d="M0 150 H600" stroke="#e5e7eb" strokeWidth={1} />
    </svg>
  );
}
