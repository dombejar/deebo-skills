const field = document.querySelector('#email2');
field.addEventListener('paste', () => {
  setTimeout(() => { field.value = field.value.trim(); });
});
