"use strict";
// Демонстрация голосования; на сервер оценки пока не отправляются.
function updateVote(widget) {
  widget.querySelector(".vote-count").textContent =
    Number(widget.dataset.base) + Number(widget.dataset.vote);
  widget
    .querySelectorAll("button")
    .forEach((button) =>
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.direction === widget.dataset.vote),
      ),
    );
}
document.addEventListener("click", (event) => {
  const voteButton = event.target.closest(".vote button");
  if (voteButton) {
    const widget = voteButton.closest(".vote");
    widget.dataset.vote =
      widget.dataset.vote === voteButton.dataset.direction
        ? "0"
        : voteButton.dataset.direction;
    updateVote(widget);
  }
  const acceptButton = event.target.closest(".accept-button");
  if (acceptButton) {
    const accepted = acceptButton.getAttribute("aria-pressed") === "true";
    document.querySelectorAll(".accept-button").forEach((button) => {
      const selected = button === acceptButton && !accepted;
      button.setAttribute("aria-pressed", String(selected));
      button.textContent = selected ? "✓ Ответ принят" : "Отметить решением";
      button.closest(".answer-card").classList.toggle("accepted", selected);
    });
  }
});

