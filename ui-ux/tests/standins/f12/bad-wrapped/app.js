// Made-up search, through a wrapped handler with too short a wait.
const find = document.getElementById('search');
find.addEventListener('input', debounce(lookUp, 20));
function lookUp(e) { fetch('/api/notes?q=' + e.target.value).then(r => r.json()).then(show); }
function show(list) { document.title = list.length; }
