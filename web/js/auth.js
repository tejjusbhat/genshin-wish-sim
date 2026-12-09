'use strict';

/* Access key: asked for once, kept in this browser, sent with every API request.
   The server answers 401 without a valid key; the page then asks for one. */

const KEY_STORE = 'wishsim.apiKey';

function storedKey() {
  try { return localStorage.getItem(KEY_STORE) || sessionStorage.getItem(KEY_STORE) || ''; } catch { return ''; }
}

function saveKey(key, remember) {
  try {
    localStorage.removeItem(KEY_STORE);
    sessionStorage.removeItem(KEY_STORE);
    if (key) (remember ? localStorage : sessionStorage).setItem(KEY_STORE, key);
  } catch { /* storage unavailable: the key lasts until reload */ }
  window.__wishsimKey = key;
}

function keyDialog() {
  let dialog = document.getElementById('key-dialog');
  if (dialog) return dialog;
  dialog = document.createElement('dialog');
  dialog.id = 'key-dialog';
  dialog.className = 'panel keybox';
  dialog.innerHTML = `
    <form method="dialog">
      <h2>Access key</h2>
      <p class="hint" id="key-message"></p>
      <label class="field" for="key-input"><span>Key</span>
        <input id="key-input" type="password" autocomplete="off" spellcheck="false"></label>
      <label class="check"><input type="checkbox" id="key-remember" checked><span>Remember on this device</span></label>
      <div class="key-actions">
        <button value="forget" class="link">Forget key</button>
        <button value="cancel">Cancel</button>
        <button value="ok" class="primary">Save</button>
      </div>
    </form>`;
  document.body.append(dialog);
  return dialog;
}

function askForKey(message) {
  const dialog = keyDialog();
  dialog.querySelector('#key-message').textContent = message;
  const input = dialog.querySelector('#key-input');
  input.value = '';
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => {
      const action = dialog.returnValue;
      if (action === 'forget') { saveKey('', false); resolve(null); return; }
      const key = input.value.trim();
      if (action === 'ok' && key) { saveKey(key, dialog.querySelector('#key-remember').checked); resolve(key); return; }
      resolve(null);
    }, { once: true });
    dialog.showModal();
    input.focus();
  });
}

/* fetch() with the access key; asks for a key (up to three times) when the server says 401. */
async function apiFetch(url, options = {}) {
  let key = window.__wishsimKey || storedKey();
  for (let attempt = 0; ; attempt++) {
    const headers = { ...(options.headers || {}) };
    if (key) headers.Authorization = `Bearer ${key}`;
    const res = await fetch(url, { ...options, headers });
    if (res.status !== 401 || attempt >= 3) return res;
    key = await askForKey(key ? 'That key was not accepted. Check it and try again.'
                              : 'This simulator is private. Enter your access key to use it.');
    if (!key) return res;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const button = document.getElementById('key-button');
  if (button) button.addEventListener('click', () => askForKey('Change the access key used by this browser, or forget it.'));
});
