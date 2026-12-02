const menuButton = document.querySelector('.menu-toggle');
const sidebar = document.querySelector('#sidebar');

function closeMenu() {
  document.body.classList.remove('sidebar-open');
  menuButton?.setAttribute('aria-expanded', 'false');
}

menuButton?.addEventListener('click', () => {
  const isOpen = document.body.classList.toggle('sidebar-open');
  menuButton.setAttribute('aria-expanded', String(isOpen));
});
document.addEventListener('click', (event) => {
  if (!sidebar?.contains(event.target) && !menuButton?.contains(event.target)) closeMenu();
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') closeMenu();
});

function setFormBusy(form) {
  const button = form.querySelector('button[type="submit"]');
  if (!button) return;
  if (!button.dataset.originalLabel) {
    button.dataset.originalLabel = button.textContent.trim();
  }
  button.disabled = true;
  button.textContent = form.dataset.busyLabel || 'Saving…';
}

window.addEventListener('pageshow', (event) => {
  if (!event.persisted) return;
  document.querySelectorAll('form').forEach((form) => {
    delete form.dataset.confirmed;
    const button = form.querySelector('button[type="submit"]');
    if (button && button.dataset.originalLabel) {
      button.disabled = false;
      button.textContent = button.dataset.originalLabel;
    }
  });
});

const confirmDialog = document.querySelector('[data-confirm-dialog]');
const confirmTitle = document.querySelector('#confirmation-title');
const confirmDescription = document.querySelector('#confirmation-description');
const confirmAccept = document.querySelector('[data-confirm-accept]');
let pendingConfirmForm = null;

if (confirmDialog) {
  confirmDialog.addEventListener('close', () => {
    const form = pendingConfirmForm;
    pendingConfirmForm = null;
    if (confirmDialog.returnValue === 'confirm' && form) {
      form.dataset.confirmed = 'true';
      setFormBusy(form);
      form.submit();
    }
    confirmDialog.returnValue = '';
  });
}

document.querySelectorAll('form[data-confirm]').forEach((form) => {
  form.addEventListener('submit', (event) => {
    if (form.dataset.confirmed === 'true') {
      setFormBusy(form);
      return;
    }
    event.preventDefault();
    const message = form.dataset.confirm || 'Are you sure you want to continue?';
    if (!confirmDialog || typeof confirmDialog.showModal !== 'function') {
      if (window.confirm(message)) {
        form.dataset.confirmed = 'true';
        setFormBusy(form);
        form.submit();
      }
      return;
    }
    pendingConfirmForm = form;
    if (confirmTitle) confirmTitle.textContent = form.dataset.confirmTitle || 'Confirm action';
    if (confirmDescription) confirmDescription.textContent = message;
    if (confirmAccept) confirmAccept.textContent = form.dataset.confirmButton || 'Confirm';
    confirmDialog.returnValue = '';
    confirmDialog.showModal();
  });
});

document.querySelectorAll('form[data-record-form]:not([data-confirm])').forEach((form) => {
  form.addEventListener('submit', (event) => {
    if (!event.defaultPrevented) setFormBusy(form);
  });
});

function getPasswordFieldLabel(input) {
  if (!input.id) return 'password';
  const label = document.querySelector(`label[for="${CSS.escape(input.id)}"]`);
  if (!label) return 'password';
  const clone = label.cloneNode(true);
  clone.querySelectorAll('.asteriskField, .visually-hidden').forEach((node) => node.remove());
  const text = clone.textContent.replace(/\s+/g, ' ').trim().toLowerCase();
  return text || 'password';
}

const passwordTemplate = document.querySelector('#password-toggle-template');
if (passwordTemplate) {
  document.querySelectorAll('input[type="password"]').forEach((input) => {
    if (input.closest('.password-field') || !input.parentNode) return;
    const wrapper = document.createElement('div');
    wrapper.className = 'password-field';
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);

    const fragment = passwordTemplate.content.cloneNode(true);
    const toggleButton = fragment.querySelector('.password-toggle');
    const showIcon = fragment.querySelector('[data-eye-show]');
    const hideIcon = fragment.querySelector('[data-eye-hide]');
    const fieldLabel = getPasswordFieldLabel(input);

    toggleButton.setAttribute('aria-label', `Show ${fieldLabel}`);
    toggleButton.addEventListener('click', () => {
      const reveal = input.type === 'password';
      input.type = reveal ? 'text' : 'password';
      toggleButton.setAttribute('aria-pressed', String(reveal));
      toggleButton.setAttribute('aria-label', `${reveal ? 'Hide' : 'Show'} ${fieldLabel}`);
      if (showIcon) showIcon.hidden = reveal;
      if (hideIcon) hideIcon.hidden = !reveal;
      input.focus({ preventScroll: true });
    });

    wrapper.appendChild(fragment);
  });
}

function dismissToast(toast) {
  const region = toast.closest('.toast-region');
  toast.remove();
  if (region && !region.querySelector('[data-toast]')) {
    region.remove();
  }
}

document.querySelectorAll('[data-toast]').forEach((toast) => {
  const closeButton = toast.querySelector('[data-toast-close]');
  closeButton?.addEventListener('click', () => dismissToast(toast));

  const delay = Number.parseInt(toast.dataset.autoDismiss || '', 10);
  if (!Number.isFinite(delay) || delay <= 0) return;

  let timerId = window.setTimeout(() => dismissToast(toast), delay);
  const pause = () => {
    if (timerId) {
      window.clearTimeout(timerId);
      timerId = 0;
    }
  };
  const resume = () => {
    pause();
    timerId = window.setTimeout(() => dismissToast(toast), delay);
  };
  toast.addEventListener('mouseenter', pause);
  toast.addEventListener('mouseleave', resume);
  toast.addEventListener('focusin', pause);
  toast.addEventListener('focusout', resume);
});
