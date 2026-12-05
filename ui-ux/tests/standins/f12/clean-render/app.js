// Made-up page: the search box only draws what is typed; a separate filter loads the list once.
const search = document.getElementById('search');
search.addEventListener('input', e => render(e.target.value));
function render(word) { document.getElementById('out').textContent = word; }
function loadAll() {
  return fetch('/api/notes').then(r => r.json());
}
loadAll();
