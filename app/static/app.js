const form = document.getElementById("chatForm");
const messages = document.getElementById("messages");
const toolLog = document.getElementById("toolLog");
const messageInput = document.getElementById("messageInput");
const submitButton = form.querySelector('button[type="submit"], button:not([type])');

// ── Session management ────────────────────────────────────────────────
let sessions = [];
let currentSessionId = null;

function genId() {
    return Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
}

function renderSessionList() {
    const list = document.getElementById("sessionList");
    if (!list) { return; }
    list.innerHTML = "";
    const hasAnyHistory = sessions.some((s) => s.history.length > 0);
    if (!hasAnyHistory) { return; }
    sessions.forEach((s) => {
        const item = document.createElement("div");
        item.className = "session-item" + (s.id === currentSessionId ? " active" : "");
        item.textContent = s.title;
        item.title = s.title;
        item.addEventListener("click", () => switchSession(s.id));
        list.appendChild(item);
    });
}

function createSession() {
    const id = genId();
    sessions.unshift({ id, title: "新会话", history: [] });
    currentSessionId = id;
    messages.innerHTML = "";
    renderSessionList();
}

function switchSession(id) {
    if (id === currentSessionId) { return; }
    currentSessionId = id;
    messages.innerHTML = "";
    const session = sessions.find((s) => s.id === id);
    if (session) {
        session.history.forEach(({ role, text }) => {
            const article = document.createElement("article");
            article.className = `bubble ${role}`;
            article.textContent = text;
            messages.appendChild(article);
        });
        messages.scrollTop = messages.scrollHeight;
    }
    renderSessionList();
}

// Init first session
createSession();
document.getElementById("newSessionBtn").addEventListener("click", createSession);

function addBubble(role, text) {
    const article = document.createElement("article");
    article.className = `bubble ${role}`;
    article.textContent = text;
    messages.appendChild(article);
    messages.scrollTop = messages.scrollHeight;
    return article;
}

function addToolLog(entry) {
    if (!toolLog) {
        return;
    }
    const item = document.createElement("div");
    item.className = "tool-entry";
    const result = entry.ok ? "ok" : "failed";
    item.textContent = `${entry.tool}: ${result}`;
    toolLog.prepend(item);
}

function formatObjectEntries(obj) {
    return Object.entries(obj).map(([key, value]) => `${key}: ${value}`);
}

function setSubmitting(isSubmitting) {
    if (!submitButton) {
        return;
    }
    submitButton.disabled = isSubmitting;
    submitButton.textContent = isSubmitting ? "发送中" : "发送";
}

async function fetchJsonFallback(sessionId, userId, message) {
    const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, user_id: userId, message }),
    });

    if (!response.ok) {
        throw new Error(`Fallback chat failed with status ${response.status}`);
    }

    return response.json();
}

async function handleStreamResponse(response, assistantBubble) {
    if (!response.ok || !response.body) {
        throw new Error(`Stream chat failed with status ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let receivedToken = false;

    while (true) {
        const { value, done } = await reader.read();
        if (done) {
            break;
        }

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
            if (!line.trim()) {
                continue;
            }

            const eventPayload = JSON.parse(line);

            if (eventPayload.type === "tool") {
                addToolLog(eventPayload.data);
            }

            if (eventPayload.type === "error") {
                assistantBubble.textContent = `诊断过程中出现异常：${eventPayload.data.message}`;
            }

            if (eventPayload.type === "status") {
                if (!receivedToken) {
                    assistantBubble.textContent = eventPayload.data.message || "正在处理...";
                }
            }

            if (eventPayload.type === "token") {
                if (!receivedToken) {
                    assistantBubble.textContent = "";
                    receivedToken = true;
                }
                assistantBubble.textContent += eventPayload.data.token;
                messages.scrollTop = messages.scrollHeight;
            }

            if (eventPayload.type === "final") {
                if (!receivedToken && eventPayload.data.response_text) {
                    assistantBubble.textContent = eventPayload.data.response_text;
                }
            }
        }
    }

    if (buffer.trim()) {
        const eventPayload = JSON.parse(buffer);
        if (eventPayload.type === "final") {
            if (!receivedToken && eventPayload.data.response_text) {
                assistantBubble.textContent = eventPayload.data.response_text;
            }
        }
    }
}

messageInput.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) {
        return;
    }

    event.preventDefault();
    form.requestSubmit();
});

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const userId = document.getElementById("userId").value.trim();
    const message = messageInput.value.trim();

    if (!message) {
        return;
    }

    const session = sessions.find((s) => s.id === currentSessionId);

    addBubble("user", message);
    if (session) {
        session.history.push({ role: "user", text: message });
        if (session.title === "新会话") {
            session.title = message.length > 22 ? message.slice(0, 22) + "…" : message;
            renderSessionList();
        }
    }

    const assistantBubble = addBubble("assistant", "正在诊断，请稍候...");
    messageInput.value = "";
    setSubmitting(true);

    try {
        const response = await fetch("/api/chat/stream", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_id: currentSessionId, user_id: userId, message }),
        });

        await handleStreamResponse(response, assistantBubble);
    } catch (error) {
        try {
            const fallback = await fetchJsonFallback(currentSessionId, userId, message);
            assistantBubble.textContent = fallback.message || "未收到模型回复。";
        } catch (fallbackError) {
            const reason = fallbackError.message || error.message || "未知错误";
            assistantBubble.textContent = `诊断失败：${reason}`;
        }
    } finally {
        if (session) {
            session.history.push({ role: "assistant", text: assistantBubble.textContent });
        }
        setSubmitting(false);
        messages.scrollTop = messages.scrollHeight;
    }
});
