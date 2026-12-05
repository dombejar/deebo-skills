document.addEventListener('keydown', (e) => {
  if (e.key === 'n' && (e.ctrlKey || e.metaKey)) {
    addNote();
  }
});
const list = document.querySelector('#notes');
list.addEventListener('keydown', (e) => {
  if (e.key === 'j') next();
});
const email = document.querySelector('#email');
email.addEventListener('paste', () => {
  setTimeout(() => { email.value = email.value.trim(); });
});
