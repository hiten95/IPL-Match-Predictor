function syncFixture(doc) {
  const picks = [...doc.querySelectorAll('.team-picker')].map(picker => {
    const select = picker.querySelector('select'), img = picker.querySelector('img');
    img.src = select.selectedOptions[0].dataset.logo;
    img.alt = select.value + ' logo';
    return select.value;
  });
  const forecast = doc.querySelector('#forecast');
  const same = picks[0] === picks[1];
  const changed = forecast && (forecast.dataset.a !== picks[0] || forecast.dataset.b !== picks[1]);
  if (forecast) forecast.hidden = Boolean(changed);
  doc.querySelector('form button').disabled = same;
  doc.querySelector('#fixture-notice').textContent = same ? 'Choose two different teams.'
    : changed ? 'Teams changed. Select Estimate win chances for this fixture.' : '';
}
if (typeof document !== 'undefined') {
  document.querySelector('form').addEventListener('change', () => syncFixture(document));
  syncFixture(document);
}
if (typeof module !== 'undefined') module.exports = syncFixture;
