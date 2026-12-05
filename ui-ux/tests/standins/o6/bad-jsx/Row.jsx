import { TrashIcon } from './icons';

export function MadeUpRow({ onDrop }) {
  return (
    <div className="row">
      <span>Made-up row</span>
      <button type="button" onClick={onDrop}><TrashIcon /></button>
    </div>
  );
}
