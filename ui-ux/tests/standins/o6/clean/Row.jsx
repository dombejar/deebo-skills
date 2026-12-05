import { TrashIcon } from './icons';

export function MadeUpRow({ onDrop, label }) {
  return (
    <div className="row">
      <button type="button" aria-label="Delete the made-up row" onClick={onDrop}><TrashIcon /></button>
      <button type="button" onClick={onDrop}><TrashIcon /> {label}</button>
    </div>
  );
}
