function syncFixture(doc) {
  const picks = [...doc.querySelectorAll('.team-picker')].map(picker => {
    const select = picker.querySelector('select'), img = picker.querySelector('img');
    img.src = select.selectedOptions[0].dataset.logo;
    img.alt = select.value + ' logo';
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
  const form = document.querySelector('.fixture');
  if (form) {
    form.addEventListener('change', () => syncFixture(document));
    window.addEventListener('pageshow', event => {
      if (event.persisted || document.querySelector('#forecast')) syncFixture(document);
    });
  }
}
if (typeof module !== 'undefined') module.exports = syncFixture;
