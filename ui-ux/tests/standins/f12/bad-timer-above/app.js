// Made-up page: a timer for a banner, then a search with no wait.
setTimeout(() => { document.body.classList.add('ready'); }, 300);
const box = document.getElementById('search');
box.addEventListener('input', e => {
  fetch('/api/notes?q=' + e.target.value).then(r => r.json()).then(show);
});
function show(list) { document.title = list.length; }
