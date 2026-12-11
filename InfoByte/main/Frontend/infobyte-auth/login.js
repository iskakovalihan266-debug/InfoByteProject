// Бұл файл тек өз HTML бетінде қолданылады.
const form = document.querySelector('#auth-form');
const email = document.querySelector('#email');
const password = document.querySelector('#password');
const status = document.querySelector('#form-status');
const toggle = document.querySelector('.password-toggle');
const destination = new URLSearchParams(location.search).get("next") || "";
const practiceLink = /^\/practice\/(?:#[^\r\n]*)?$/.test(destination);
if (practiceLink) {
  form.ownerDocument.querySelectorAll('a[href="register.html"]').forEach(link => {
    link.href = "register.html?next=" + encodeURIComponent(destination);
  });
}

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

  const firstError = form.querySelector('[aria-invalid="true"]');
  if (firstError) {
    firstError.focus();
    return;
  }
  try {
    await api("/sessions", "POST", {email: email.value, password: password.value, remember: document.querySelector("#remember").checked});

    const next = new URLSearchParams(location.search).get("next");
    const libraryLink = next && /^\/library\.html(?:\?|$)/.test(next);
    location.replace(libraryLink || practiceLink ? next : "/welcome.html");
  } catch (error) {
    status.classList.add('is-error');
    status.textContent = error.message;
  }
});

if (new URLSearchParams(location.search).has('registered')) status.textContent = 'Тіркелу сәтті аяқталды. Енді аккаунтқа кіріңіз.';


