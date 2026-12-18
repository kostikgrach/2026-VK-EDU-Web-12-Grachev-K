"use strict";

const errorBox = document.querySelector("#ajax-error");

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
  errorBox.scrollIntoView({ block: "nearest" });
}

async function postAction(url, values) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
      "Accept": "application/json",
    },
    body: new URLSearchParams(values),
  });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) {
    const login = new URL(document.body.dataset.loginUrl, location.origin);
    login.searchParams.set("next", location.pathname + location.search);
    location.assign(login.href);
    throw new Error("Сессия завершилась. Войдите снова.");
  }
  if (!response.ok) {
    const details = Object.values(data.errors || {}).flat().map(error => error.message);
    throw new Error(details.join(" ") || data.error || `Ошибка сервера (${response.status}). Обновите страницу.`);
  }
  return data;
}

document.addEventListener("click", async event => {
  const voteButton = event.target.closest("[data-vote-widget] button[data-direction]");
  const acceptButton = event.target.closest("button[data-accept]");
  if (!voteButton && !acceptButton) return;
  const widget = voteButton ? voteButton.closest("[data-vote-widget]") : null;
  const buttons = [...(widget ? widget.querySelectorAll("button") : document.querySelectorAll("button[data-accept]"))];
  if ((voteButton || acceptButton).disabled) return;
  errorBox.hidden = true;
  buttons.forEach(button => { button.disabled = true; });
  try {
    if (widget) {
      const data = await postAction(widget.dataset.endpoint, { id: widget.dataset.id, value: voteButton.dataset.direction });
      widget.querySelector(".vote-count").textContent = data.rating;
      widget.querySelectorAll("button[data-direction]").forEach(button => {
        button.setAttribute("aria-pressed", String(Number(button.dataset.direction) === data.vote));
      });
    } else {
      const data = await postAction(acceptButton.dataset.endpoint, {
        question: acceptButton.dataset.question,
        answer: acceptButton.dataset.answer,
      });
      document.querySelectorAll(".answer-card").forEach(card => {
        const selected = Number(card.dataset.answer) === data.accepted_answer_id;
        card.classList.toggle("accepted", selected);
        const button = card.querySelector("button[data-accept]");
        if (button) {
          button.setAttribute("aria-pressed", String(selected));
          button.textContent = selected ? "✓ Ответ принят" : "Отметить решением";
        }
      });
    }
  } catch (error) {
    showError(error instanceof TypeError ? "Не удалось связаться с сервером. Проверьте соединение." : error.message);
  } finally {
    buttons.forEach(button => { button.disabled = false; });
  }
});
