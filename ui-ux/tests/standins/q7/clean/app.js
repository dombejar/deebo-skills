document.addEventListener('keydown', (e) => {
  if (e.key === 'n' && (e.ctrlKey || e.metaKey)) {
    newNote();
  }
});
const list = document.querySelector('#notes');
list.addEventListener('keydown', (e) => {
  if (e.key === 'j') next();
});
