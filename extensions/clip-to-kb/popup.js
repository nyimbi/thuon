// Thuon Clip-to-KB: send the active tab (or its text selection) to
// POST {baseUrl}/api/clip, which ingests it into the Thuon KB.
// NOTE: the optional token below is stored in chrome.storage.local
// (plaintext at rest, standard MV3 tradeoff) and sent to whatever base
// URL is configured. Use the scoped THUON_CLIP_TOKEN (clip endpoint
// only), not the full Thuon API token, so a compromised extension
// profile cannot call the rest of the API. Leave empty when auth is off.
const statusEl = document.getElementById('status');
const baseUrlEl = document.getElementById('baseUrl');
const tokenEl = document.getElementById('token');

function setStatus(msg) {
  statusEl.textContent = msg;
}

async function loadSettings() {
  const saved = await chrome.storage.local.get(['baseUrl', 'token']);
  if (saved.baseUrl) baseUrlEl.value = saved.baseUrl;
  if (saved.token) tokenEl.value = saved.token;
}

document.getElementById('clipBtn').addEventListener('click', async () => {
  const baseUrl = (baseUrlEl.value || 'http://127.0.0.1:5111').replace(/\/+$/, '');
  const token = tokenEl.value || '';
  await chrome.storage.local.set({ baseUrl, token });
  setStatus('Clipping…');
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) throw new Error('no active tab');
    const injected = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        const sel = window.getSelection ? String(window.getSelection()) : '';
        const text = sel && sel.trim() ? sel : (document.body ? document.body.innerText : '');
        return { title: document.title || '', text: (text || '').slice(0, 200000) };
      },
    });
    const data = injected && injected[0] && injected[0].result ? injected[0].result : {};
    if (!data.text || !data.text.trim()) throw new Error('no text found on this page');
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers['X-API-Token'] = token;
    const resp = await fetch(baseUrl + '/api/clip', {
      method: 'POST',
      headers,
      body: JSON.stringify({ url: tab.url || '', title: data.title || tab.title || '', text: data.text }),
    });
    const body = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(body.error || ('HTTP ' + resp.status));
    setStatus('Clipped ✓ chunks added: ' + (body.chunks_added ?? '?'));
  } catch (e) {
    setStatus('Failed: ' + e.message);
  }
});

document.getElementById('fileInput').addEventListener('change', async (event) => {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const baseUrl = (baseUrlEl.value || 'http://127.0.0.1:5111').replace(/\/+$/, '');
  const token = tokenEl.value || '';
  setStatus('Importing ' + file.name + '…');
  try {
    const buf = new Uint8Array(await file.arrayBuffer());
    let binary = '';
    for (let i = 0; i < buf.length; i += 0x8000) {
      binary += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    }
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers['X-API-Token'] = token;
    const resp = await fetch(baseUrl + '/api/import', {
      method: 'POST',
      headers,
      body: JSON.stringify({ filename: file.name, content_base64: btoa(binary) }),
    });
    const body = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(body.error || ('HTTP ' + resp.status));
    setStatus('Imported ✓ chunks added: ' + (body.chunks_added ?? '?'));
  } catch (e) {
    setStatus('Import failed: ' + e.message);
  }
});

loadSettings();
