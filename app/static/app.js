const messagesEl = document.getElementById("messages");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const SESSION_KEY = "claude-chat-session";

function newSessionId() {
  return (crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`).replace(/[^A-Za-z0-9-]/g, "");
}

// The server keeps the conversation (LangChain memory); the browser only
// remembers which session it belongs to.
let sessionId = localStorage.getItem(SESSION_KEY) || newSessionId();
localStorage.setItem(SESSION_KEY, sessionId);
let history = [];

function renderMarkdown(text) {
  if (window.marked && window.DOMPurify) return DOMPurify.sanitize(marked.parse(text));
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML.replace(/\n/g, "<br>");
}

function addBubble(role, text = "") {
  messagesEl.querySelector(".empty")?.remove();
  const el = document.createElement("div");
  el.className = `msg ${role}`;
  if (role === "user") el.textContent = text;
  else el.innerHTML = renderMarkdown(text);
  messagesEl.appendChild(el);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return el;
}

function renderAll() {
  messagesEl.innerHTML = history.length ? "" : '<div class="empty">Ask me anything to get started.</div>';
  history.forEach((m) => addBubble(m.role, m.content));
}

async function send(text) {
  addBubble("user", text);
  const bubble = addBubble("assistant");
  bubble.classList.add("typing");
  sendBtn.disabled = true;

  let reply = "";
  let failed = false;
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text }),
    });
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop();
      for (const raw of events) {
        if (!raw.startsWith("data: ")) continue;
        const evt = JSON.parse(raw.slice(6));
        if (evt.type === "text") {
          reply += evt.text;
          bubble.innerHTML = renderMarkdown(reply);
          messagesEl.scrollTop = messagesEl.scrollHeight;
        } else if (evt.type === "error") {
          failed = true;
          bubble.classList.add("error");
          bubble.textContent = evt.message;
        }
      }
    }
  } catch (err) {
    failed = true;
    bubble.classList.add("error");
    bubble.textContent = `Request failed: ${err.message}`;
  } finally {
    bubble.classList.remove("typing");
    sendBtn.disabled = false;
    input.focus();
  }

  if (!failed && reply) {
    history.push({ role: "user", content: text }, { role: "assistant", content: reply });
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text || sendBtn.disabled) return;
  input.value = "";
  input.style.height = "auto";
  send(text);
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
});
input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = `${input.scrollHeight}px`;
});

document.getElementById("new-chat").addEventListener("click", async () => {
  await fetch(`/api/history/${sessionId}`, { method: "DELETE" }).catch(() => {});
  sessionId = newSessionId();
  localStorage.setItem(SESSION_KEY, sessionId);
  history = [];
  renderAll();
});

async function loadHistory() {
  try {
    const res = await fetch(`/api/history/${sessionId}`);
    if (res.ok) history = await res.json();
  } catch { /* server unreachable: start empty */ }
  renderAll();
}

loadHistory();
