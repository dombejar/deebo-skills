// Made-up search, through a named handler.
const query = document.querySelector('#query');
query.addEventListener('keyup', runSearch);
function runSearch(e) {
  fetch('/api/find?q=' + e.target.value).then(r => r.json()).then(list => { document.title = list.length; });
}
