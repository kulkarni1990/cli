const messagesEl = document.getElementById("messages");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const STORAGE_KEY = "claude-chat-history";

let history = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");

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

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(history)); }

function renderAll() {
  messagesEl.innerHTML = history.length ? "" : '<div class="empty">Ask me anything to get started.</div>';
  history.forEach((m) => addBubble(m.role, m.content));
}

async function send(text) {
  history.push({ role: "user", content: text });
  save();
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
      body: JSON.stringify({ messages: history }),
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

  if (failed || !reply) {
    history.pop(); // drop the unanswered user turn so the next request stays valid
  } else {
    history.push({ role: "assistant", content: reply });
  }
  save();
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

document.getElementById("new-chat").addEventListener("click", () => {
  history = [];
  save();
  renderAll();
});

renderAll();
