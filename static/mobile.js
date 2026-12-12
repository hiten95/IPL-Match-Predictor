// The static export has one server-rendered page per fixture and condition.
const fixtureForm = document.querySelector('form.fixture');
if (fixtureForm) {
  fixtureForm.addEventListener('submit', event => {
    event.preventDefault();
    const fields = fixtureForm.elements;
    const first = fields.namedItem('a').selectedOptions[0].dataset.code;
    const second = fields.namedItem('b').selectedOptions[0].dataset.code;
    if (first === second) return;
    const ground = fields.namedItem('home').value;
    const toss = fields.namedItem('toss').value;
    location.assign('/fixtures/' + [first, second, ground, toss].join('-') + '.html');
  }, true);
}
