"use strict";
(() => {
  const section = document.querySelector('#answers');
  if (!section) return;
  const list = document.querySelector('#answer-list');
  const status = document.querySelector('#realtime-status');
  status.textContent = 'Подключение обновлений ответов…';
  if (typeof Centrifuge === 'undefined') {
    status.textContent = 'Не удалось загрузить библиотеку обновлений.';
    return;
  }
  const seen = new Set([...list.querySelectorAll('.answer-card[data-answer]')].map(card => Number(card.dataset.answer)));
  async function getToken() {
    const response = await fetch(section.dataset.tokenUrl, {cache: 'no-store'});
    if (!response.ok) throw new Error('Connection token unavailable');
    return (await response.json()).token;
  }
  const endpoint = new URL(section.dataset.wsPath, location.href);
  endpoint.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const client = new Centrifuge(endpoint.href, {getToken});
  const subscription = client.newSubscription('questions:' + section.dataset.question);
  // Последовательная обработка публикаций исключает гонки загрузки карточек.
  let pending = Promise.resolve();
  async function receive(data) {
    const id = Number(data.answer_id);
    if (Number(data.question_id) !== Number(section.dataset.question) || !id || seen.has(id)) return;
    if (Number(section.dataset.page) !== 1) {
      seen.add(id);
      window.alert('Появился новый ответ. Откройте первую страницу ответов или обновите страницу.');
      return;
    }
    const url = section.dataset.fragmentUrl.replace('/0/', '/' + id + '/');
    const response = await fetch(url);
    if (!response.ok) throw new Error('Answer unavailable');
    const fragment = await response.json();
    list.querySelector('.empty-state')?.remove();
    list.insertAdjacentHTML('afterbegin', fragment.html);
    seen.add(id);
    const cards = [...list.querySelectorAll('.answer-card[data-answer]')];
    cards.slice(10).forEach(card => card.remove());
    section.querySelector('[data-answer-total]').textContent = fragment.total;
    document.querySelector('[data-question-answer-total]').textContent = fragment.total;
    document.querySelector('#answer-pagination').innerHTML = fragment.pagination;
    status.textContent = 'Добавлен новый ответ.';
  }
  subscription.on('publication', context => {
    pending = pending.then(() => receive(context.data)).catch(() => {
      status.textContent = 'Не удалось загрузить новый ответ. Обновите страницу.';
    });
  });
  client.on('connecting', () => { status.textContent = 'Подключение обновлений ответов…'; });
  client.on('error', () => { status.textContent = 'Обновления недоступны. Повторное подключение…'; });
  subscription.on('error', () => { status.textContent = 'Не удалось подписаться на ответы.'; });
  client.on('connected', () => { status.textContent = 'Обновления ответов подключены.'; });
  client.on('disconnected', () => { status.textContent = 'Соединение с обновлениями прервано.'; });
  subscription.subscribe();
  client.connect();
})();
