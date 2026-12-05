function save() {
  fetch('/notes').catch(() => alert('Something went wrong'));
}
