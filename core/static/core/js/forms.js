"use strict";
// Только проверка полей и предпросмотр. Обработка форм появится в следующем ДЗ.
function validateField(input) {
  const value = input.value.trim();
  if (input.required && !value) return "Заполните это поле.";
  if (
    input.type === "email" &&
    value &&
    (input.validity.typeMismatch || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value))
  )
    return "Введите корректный email, например name@example.com.";
  if (input.type === "password" && input.value.length < 8)
    return "Пароль должен содержать не менее 8 символов.";
  if (
    input.name === "confirm" &&
    input.value !== input.form.elements.password.value
  )
    return "Пароли не совпадают.";
  if (input.name === "nickname" && value.length < 3)
    return "Имя должно содержать не менее 3 символов.";
  if (input.name === "title" && value.length < 10)
    return "Заголовок должен содержать не менее 10 символов.";
  if (["body", "answer"].includes(input.name) && value.length < 20)
    return "Добавьте подробности: не менее 20 символов.";
  if (
    input.name === "tags" &&
    (value.split(",").filter((item) => item.trim()).length > 3 ||
      !value.split(",").some((item) => item.trim()))
  )
    return "Укажите от 1 до 3 тегов через запятую.";
  if (input.type === "file" && input.files[0]) {
    if (
      !["image/png", "image/jpeg", "image/webp"].includes(input.files[0].type)
    )
      return "Выберите изображение PNG, JPEG или WebP.";
    if (input.files[0].size > 2 * 1024 * 1024)
      return "Размер файла должен быть не более 2 МБ.";
  }
  return "";
}
function showFieldError(input, message) {
  input.classList.toggle("is-invalid", Boolean(message));
  input.setAttribute("aria-invalid", String(Boolean(message)));
  document.getElementById(`${input.id}-error`).textContent = message;
}
document.querySelectorAll("form[data-kind]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const error = form.querySelector(".form-error");
    const success = form.querySelector(".form-success");
    error.hidden = true;
    success.hidden = true;
    let firstInvalid;
    form.querySelectorAll("input:not([type=hidden]),textarea").forEach((input) => {
      const message = validateField(input);
      showFieldError(input, message);
      if (message && !firstInvalid) firstInvalid = input;
    });
    if (firstInvalid) {
      error.textContent =
        "Проверьте заполнение формы. Исправьте отмеченные поля.";
      error.hidden = false;
      firstInvalid.focus();
      return;
    }
    if (form.dataset.kind === "login") {
      error.textContent =
        "Вы ввели неправильный email или пароль. Это пример ошибки входа в статическом макете.";
      error.hidden = false;
      return;
    }
    const messages = {
      ask: "Форма заполнена верно. Это статический макет: вопрос не отправлен на сервер.",
      signup:
        "Форма заполнена верно. Это статический макет: аккаунт не создан.",
      profile:
        "Изменения проверены. Это статический макет: данные не сохраняются.",
      answer:
        "Форма заполнена верно. Это демонстрация: ответ не сохраняется.",
    };

    success.textContent = messages[form.dataset.kind];
    success.hidden = false;
  });
  form.addEventListener("input", (event) => {
    if (event.target.classList.contains("is-invalid"))
      showFieldError(event.target, validateField(event.target));
    form.querySelector(".form-success").hidden = true;
  });
});
const avatarInput = document.querySelector("#avatar");
if (avatarInput)
  avatarInput.addEventListener("change", () => {
    const message = validateField(avatarInput);
    showFieldError(avatarInput, message);
    if (message) return;
    const preview = document.querySelector("#avatar-preview");
    if (preview && avatarInput.files[0]) {
      const reader = new FileReader();
      reader.onload = () => {
        preview.src = reader.result;
      };
      reader.readAsDataURL(avatarInput.files[0]);
    }
  });
