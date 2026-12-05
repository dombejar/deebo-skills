// Made-up search for the notes.
const box = document.getElementById('search');
box.addEventListener('input', e => {
  fetch('/api/notes?q=' + encodeURIComponent(e.target.value))
    .then(r => r.json())
    .then(show);
});
function show(list) { document.getElementById('out').textContent = list.length; }
