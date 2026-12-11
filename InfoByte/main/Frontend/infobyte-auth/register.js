// Бұл файл тек өз HTML бетінде қолданылады.
const form = document.querySelector('#auth-form');
const email = document.querySelector('#email');
const password = document.querySelector('#password');
const status = document.querySelector('#form-status');
const toggle = document.querySelector('.password-toggle');

function clearErrors() {
  form.querySelectorAll('.field-error').forEach(item => { item.textContent = ''; });
  form.querySelectorAll('[aria-invalid]').forEach(input => input.removeAttribute('aria-invalid'));
  status.textContent = '';
  status.classList.remove('is-info', 'is-error');
}

function showError(input, errorId, message) {
  input.setAttribute('aria-invalid', 'true');
  input.setAttribute('aria-describedby', errorId);
  document.getElementById(errorId).textContent = message;
}

toggle.addEventListener('click', () => {
  const visible = password.type === 'password';
  form.querySelectorAll('[name="password"], [name="confirmPassword"]').forEach(input => {
    input.type = visible ? 'text' : 'password';
  });
  toggle.setAttribute('aria-pressed', String(visible));
  toggle.setAttribute('aria-label', visible ? 'Құпиясөзді жасыру' : 'Құпиясөзді көрсету');
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  clearErrors();
  if (!email.value.trim() || !email.validity.valid) {
    showError(email, 'email-error', 'Жарамды электрондық поштаны енгізіңіз.');
  }
  if (password.value.length < 8) {
    showError(password, 'password-error', 'Құпиясөз кемінде 8 таңбадан тұруы керек.');
  }

  const fullName = document.querySelector('#full-name');
  const confirm = document.querySelector('#confirm-password');
  if (fullName.value.trim().length < 2) {
    showError(fullName, 'name-error', 'Аты-жөніңізді енгізіңіз.');
  }
  if (confirm.value !== password.value) {
    showError(confirm, 'confirm-error', 'Құпиясөздер бірдей емес.');
  }

  const firstError = form.querySelector('[aria-invalid="true"]');
  if (firstError) {
    firstError.focus();
    return;
  }
  try {
    await api("/users", "POST", {full_name: fullName.value, phone: document.querySelector("#phone").value.trim() || null, email: email.value, password: password.value});
    const next = new URLSearchParams(location.search).get("next") || "";
    const suffix = /^\/practice\/(?:#[^\r\n]*)?$/.test(next) ? "&next=" + encodeURIComponent(next) : "";
    location.assign("login.html?registered=1" + suffix);
  } catch (error) {
    status.classList.add('is-error');
    status.textContent = error.message;
  }
});

