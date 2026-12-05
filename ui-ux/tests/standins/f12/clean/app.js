// Made-up search that waits for the last key.
const box = document.getElementById('search');
let wait;
box.addEventListener('input', e => {
  clearTimeout(wait);
  wait = setTimeout(() => fetch('/api/notes?q=' + encodeURIComponent(e.target.value)).then(r => r.json()).then(show), 300);
});
const name = document.getElementById('name');
name.addEventListener('input', e => { document.getElementById('hello').textContent = e.target.value; });
function show(list) { document.getElementById('out').textContent = list.length; }
