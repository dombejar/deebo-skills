// Made-up page: a quick timer for a banner, then a search that waits.
setTimeout(() => { document.body.classList.add('ready'); }, 0);
const box = document.getElementById('search');
let wait;
box.addEventListener('input', e => {
  clearTimeout(wait);
  wait = setTimeout(() => fetch('/api/notes?q=' + e.target.value).then(r => r.json()).then(show), 300);
});
function show(list) { document.title = list.length; }
