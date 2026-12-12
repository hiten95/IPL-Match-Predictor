// The export contains server-rendered results from one dated snapshot.
(() => {
  const {data, logos, clubs} = JSON.parse(document.querySelector('#snapshot').textContent);
  const form = document.querySelector('.fixture');
  const forecast = document.querySelector('#forecast');
  const analysis = document.querySelector('#analysis');
  document.querySelectorAll('img[src^="/static/logos/"]').forEach(img => {
    img.src = logos[img.getAttribute('src')];
  });
  form.querySelectorAll('option[data-logo]').forEach(option => {
    option.dataset.logo = logos[option.dataset.logo];
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    const {a,b,home,toss} = Object.fromEntries(new FormData(form));
    if (a === b) return;
    const result = data[a][b];
    Object.assign(forecast.dataset, {a,b,home,toss});
    forecast.innerHTML = result.score;
    forecast.querySelector('[data-help]').onclick = () => document.querySelector('#guide').showModal();
    analysis.innerHTML = result.toss[toss] + result.grounds[home];
    form.querySelectorAll('.formdots').forEach((el,i) => { el.innerHTML = result.dots[i]; });
    form.parentElement.style.setProperty('--a', clubs[a][2]);
    form.parentElement.style.setProperty('--b', clubs[b][2]);
    syncFixture(document);
    forecast.scrollIntoView({block:'center'});
  });
  function navigate() {
    const season = ['#tracker','#squads'].includes(location.hash);
    document.querySelector('#guide').close();
    document.querySelector('#main').hidden = season;
    document.querySelector('#tracker').hidden = !season;
    document.querySelectorAll('nav a').forEach(link => {
      if (link.hash === (location.hash || '#main')) link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    });
    if (location.hash === '#squads') document.querySelector('#squads').scrollIntoView();
    else window.scrollTo(0,0);
  }
  window.addEventListener('hashchange', navigate);
  navigate();
})();
