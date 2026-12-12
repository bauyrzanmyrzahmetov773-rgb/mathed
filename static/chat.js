const log = document.querySelector('#messages');
const field = document.querySelector('#message');
const send = document.querySelector('#send');
const clear = document.querySelector('#clear');
const statusLine = document.querySelector('#status');
const csrf = document.querySelector('meta[name="chat-csrf"]').content;
let busy = false;
function formatMessage(item, content) {
  item.textContent = content;
  if (typeof renderMathInElement === 'function') {
    renderMathInElement(item, {
      delimiters: [
        {left: '$$', right: '$$', display: true},
        {left: '\\[', right: '\\]', display: true},
        {left: '\\(', right: '\\)', display: false},
        {left: '$', right: '$', display: false}
      ],
      throwOnError: false, trust: false, strict: 'ignore',
      maxExpand: 1000, maxSize: 20
    });
  }
  // Only format plain text; never interpret model output as HTML.
  const walker = document.createTreeWalker(item, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {
    if (!walker.currentNode.parentElement.closest('.katex, .katex-error')) nodes.push(walker.currentNode);
  }
  for (const node of nodes) {
    const fragment = document.createDocumentFragment();
    const pattern = /\*\*([^\n]+?)\*\*/g;
    let offset = 0;
    for (const match of node.textContent.matchAll(pattern)) {
      fragment.append(document.createTextNode(node.textContent.slice(offset, match.index)));
      const strong = document.createElement('strong');
      strong.textContent = match[1];
      fragment.append(strong);
      offset = match.index + match[0].length;
    }
    if (offset) {
      fragment.append(document.createTextNode(node.textContent.slice(offset)));
      node.replaceWith(fragment);
    }
  }
}
function bubble(role, content) { const item = document.createElement('div'); item.className = 'bubble ' + role; formatMessage(item, content); log.append(item); log.scrollTop = log.scrollHeight; return item; }
function pending(value) { busy = value; send.disabled = value; clear.disabled = value; field.disabled = value; }
async function api(method, body) {
  const response = await fetch('/api/chat', {method, headers:{'Content-Type':'application/json','X-Chat-CSRF':csrf}, ...(body ? {body:JSON.stringify(body)} : {})});
  if (response.redirected || response.status === 401) { window.location.href = '/login'; throw new Error('Қайта кіріңіз.'); }
  const data = await response.json(); if (!response.ok) throw new Error(data.error || 'Сұрау орындалмады.'); return data;
}
document.querySelector('#chat-form').addEventListener('submit', async event => {
  event.preventDefault(); if (busy || !field.value.trim()) return;
  const question = field.value.trim(); pending(true); statusLine.textContent = 'Жауап дайындалып жатыр…'; const item = bubble('user', question);
  try { const data = await api('POST', {message:question}); bubble('assistant', data.answer); field.value = ''; statusLine.textContent = ''; }
  catch (error) { item.remove(); statusLine.textContent = error.message; }
  finally { pending(false); field.focus(); }
});
clear.addEventListener('click', async () => {
  if (busy || !window.confirm('Осы сайттағы диалогты тазартқың келе ме?')) return;
  pending(true); try { await api('DELETE'); log.replaceChildren(); statusLine.textContent = 'Диалог тазартылды.'; }
  catch(error) { statusLine.textContent = error.message; } finally { pending(false); }
});
(async () => { pending(true); try { const data = await api('GET'); data.messages.forEach(m => bubble(m.role, m.content)); document.querySelector('#notice').textContent = `Жауап дайындау үшін сұрақтарың ${data.provider} қызметінде өңделеді. Осы сайттағы соңғы 16 хабарлама сақталады.`; if (!data.messages.length) bubble('assistant', 'Сәлем! Қай сыныпта оқисың? Қандай тақырыпты түсіндірейін?'); }
catch(error) { statusLine.textContent = error.message; } finally { pending(false); } })();
