const cartUrl = document.currentScript.dataset.cartUrl;
const cartForms = [];
let pendingCartAction = Promise.resolve();

for (const form of document.querySelectorAll('[data-cart-action]')) {
  const button = form.querySelector('button');
  const fields = new FormData(form);
  const key = fields.get('kind') + ':' + fields.get('object_id');
  const status = document.createElement('span');
  status.className = 'cart-action-status';
  status.setAttribute('role', 'status');
  form.append(status);

  let quantity = 0;
  let stepper;
  let count;
  let minus;
  let plus;

  if (form.dataset.updateUrl) {
    stepper = document.createElement('div');
    stepper.className = 'quantity-control';
    stepper.hidden = true;
    minus = document.createElement('button');
    plus = document.createElement('button');
    count = document.createElement('output');
    count.setAttribute('aria-live', 'polite');
    for (const [control, symbol, label, delta] of [
      [minus, '−', 'Уменьшить количество', -1],
      [plus, '+', 'Увеличить количество', 1],
    ]) {
      control.type = 'button';
      control.textContent = symbol;
      control.setAttribute('aria-label', label);
      control.addEventListener('click', () => submit(delta));
    }
    stepper.append(minus, count, plus);
    button.after(stepper);
  }

  function render(value) {
    quantity = value;
    if (form.dataset.removeUrl) {
      const selected = quantity > 0;
      form.action = selected ? form.dataset.removeUrl : form.dataset.addUrl;
      button.setAttribute('aria-pressed', String(selected));
      button.textContent = selected ? 'В корзине' : 'В корзину';
    } else if (stepper) {
      const focused = document.activeElement;
      button.hidden = quantity > 0;
      stepper.hidden = quantity === 0;
      count.textContent = quantity;
      plus.disabled = quantity >= 99;
      if (button.hidden && focused === button) minus.focus();
      if (stepper.hidden && stepper.contains(focused)) button.focus();
    }
  }

  function submit(delta = 1) {
    if (form.hasAttribute('aria-busy')) return;
    form.setAttribute('aria-busy', 'true');
    status.textContent = '';

    pendingCartAction = pendingCartAction.then(async () => {
      try {
        const body = new FormData(form);
        let url = form.action;
        if (stepper && delta < 0) {
          url = quantity <= 1 ? form.dataset.productRemoveUrl : form.dataset.updateUrl;
          if (quantity > 1) body.set('quantity', String(quantity - 1));
        }
        const response = await fetch(url, {
          method: 'POST',
          body,
          headers: { Accept: 'application/json' },
          mode: 'same-origin',
        });
        if (!response.headers.get('Content-Type')?.includes('application/json')) {
          throw new Error('Не удалось обновить корзину. Попробуйте ещё раз.');
        }
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        for (const entry of cartForms) {
          if (entry.key === key) entry.render(result.quantity);
        }
      } catch (error) {
        status.textContent = error instanceof TypeError ? 'Не удалось связаться с сервером.' : error.message;
      } finally {
        form.removeAttribute('aria-busy');
      }
    });
  }

  cartForms.push({ key, render });
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    submit();
  });
}

function refreshCartForms() {
  pendingCartAction = pendingCartAction.then(async () => {
    try {
      const response = await fetch(cartUrl, { headers: { Accept: 'application/json' }, cache: 'no-store' });
      if (!response.ok) return;
      const { quantities } = await response.json();
      for (const entry of cartForms) entry.render(quantities[entry.key] ?? 0);
    } catch {
      // Keep the server-rendered controls usable if the snapshot cannot be loaded.
    }
  });
}

if (cartForms.length) {
  refreshCartForms();
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) refreshCartForms();
  });
}
