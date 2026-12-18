"use strict";
(() => {
  const input = document.querySelector('#search');
  const list = document.querySelector('#search-suggestions');
  if (!input || !list) return;
  let timer, controller, generation = 0;
  function close() { list.hidden = true; input.setAttribute('aria-expanded', 'false'); }
  input.addEventListener('input', () => {
    clearTimeout(timer);
    controller?.abort();
    const current = ++generation;
    const query = input.value.trim();
    close();
    if (query.length < 2) return;
    timer = setTimeout(async () => {
      controller = new AbortController();
      try {
        const response = await fetch(input.dataset.suggestionsUrl + '?q=' + encodeURIComponent(query), {signal: controller.signal});
        if (!response.ok) return;
        const data = await response.json();
        if (current !== generation) return;
        list.replaceChildren();
        for (const item of data.results) {
          const li = document.createElement('li');
          const link = document.createElement('a');
          link.href = item.url;
          link.textContent = item.title;
          li.append(link); list.append(li);
        }
        list.hidden = !data.results.length;
        input.setAttribute('aria-expanded', String(!list.hidden));
      } catch (error) { if (error.name !== 'AbortError') close(); }
    }, 300);
  });
  document.addEventListener('click', event => { if (!event.target.closest('.search')) close(); });
  input.addEventListener('keydown', event => {
    if (event.key === 'Escape') close();
    if (event.key === 'ArrowDown' && !list.hidden) {
      event.preventDefault(); list.querySelector('a')?.focus();
    }
  });
})();
