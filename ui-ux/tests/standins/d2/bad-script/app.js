function removeNote(id) {
  if (window.confirm('Delete this note?')) {
    notes.delete(id);
  }
}
