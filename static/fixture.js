function syncFixture(doc) {
  const picks = [...doc.querySelectorAll('.team-picker')].map(picker => {
    const select = picker.querySelector('select'), img = picker.querySelector('img');
    img.src = select.selectedOptions[0].dataset.logo;
    img.alt = select.value + ' logo';
    if (img.dataset) img.dataset.teamCode = select.selectedOptions[0].dataset.code;
    const stars = picker.querySelector('.title-stars');
    if (stars) {
      const count = Number(select.selectedOptions[0].dataset.titles);
      stars.textContent = '★'.repeat(count);
      stars.title = count + ' IPL titles through 2026';
      stars.setAttribute('aria-label', stars.title);
    }
    const portrait = picker.querySelector('.portrait');
    if (portrait) {
      const {photo, player} = select.selectedOptions[0].dataset;
      portrait.src = photo;
      portrait.alt = player;
      picker.querySelector('.player-name').textContent = player;
    }
    const label = picker.querySelector('label span');
    if (label) label.textContent = select.value;
    if (select.name) {
      for (const option of doc.querySelectorAll('option[data-side="' + select.name + '"]')) {
        option.textContent = select.selectedOptions[0].dataset.code + option.dataset.tail;
      }
    }
    return select.value;
  });
  const forecast = doc.querySelector('#forecast');
  const same = picks[0] === picks[1];
  const home = doc.querySelector('#home');
  const toss = doc.querySelector('#toss');
  const changed = forecast && (forecast.dataset.a !== picks[0] || forecast.dataset.b !== picks[1]
    || (home && home.value !== forecast.dataset.home)
    || (toss && toss.value !== forecast.dataset.toss));
  if (forecast) forecast.hidden = Boolean(changed);
  const analysis = doc.querySelector('#analysis');
  if (analysis) analysis.hidden = Boolean(changed);
  for (const dots of doc.querySelectorAll('.formdots')) {
    dots.hidden = !forecast || forecast.dataset.a !== picks[0] || forecast.dataset.b !== picks[1];
  }
  doc.querySelector('.primary').disabled = same;
  doc.querySelector('#fixture-notice').textContent = same ? 'Choose two different teams.'
    : changed ? 'Fixture changed. Select Update prediction to see the new estimates.'
    : forecast ? '' : 'Select Update prediction to try again.';
}
if (typeof document !== 'undefined') {
  const guide = document.querySelector('#guide');
  document.querySelectorAll('[data-help]').forEach(button =>
    button.addEventListener('click', () => guide.showModal()));
  document.querySelectorAll('.ev .compare, .monitor table').forEach(table => {
    const headings = Array.from(table.tHead.rows[0].cells, cell => cell.textContent);
    for (const row of table.tBodies[0].rows) {
      Array.from(row.cells).forEach((cell, index) => {
        if (index && cell.colSpan === 1) cell.dataset.label = headings[index];
      });
    }
    table.classList.add('stackable');
  });
  const form = document.querySelector('.fixture');
  if (form) {
    const submit = form.querySelector('.primary');
    const caption = submit.querySelector('span');
    let timeout;
    function ready() {
      clearTimeout(timeout);
      submit.removeAttribute('aria-busy');
      caption.textContent = 'Update prediction';
      syncFixture(document);
    }
    form.addEventListener('change', ready);
    form.addEventListener('submit', event => {
      if (event.defaultPrevented || submit.disabled) return;
      submit.disabled = true;
      submit.setAttribute('aria-busy', 'true');
      caption.textContent = 'Updating...';
      timeout = setTimeout(ready, 15000);
    });
    window.addEventListener('pageshow', event => {
      if (event.persisted || document.querySelector('#forecast')) ready();
    });
  }
}
if (typeof module !== 'undefined') module.exports = syncFixture;
