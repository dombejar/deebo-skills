import { TrashIcon } from './icons';

export function MadeUpRow({ onDrop }) {
  return <button type="button" onClick={onDrop}><TrashIcon aria-label="Delete the made-up row" /></button>;
}
