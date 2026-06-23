// ===== State =====
let sessionId = "session_" + Date.now() + "_" + Math.random().toString(36).slice(2, 8);
let isProcessing = false;

// ===== DOM refs =====
const chatMessages = document.getElementById("chatMessages");
const messageInput = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const apiStatus = document.getElementById("apiStatus");
const dbStats = document.getElementById("dbStats");

// ===== Init =====
document.addEventListener("DOMContentLoaded", async () => {
    initInput();
    loadProvinces();
    loadDbStats();
    checkApiKey();
});

function initInput() {
    messageInput.addEventListener("input", () => {
        autoResize(messageInput);
        sendBtn.disabled = !messageInput.value.trim();
    });
}

function autoResize(el) {
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 120) + "px";
}

function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
}

// ===== API Check =====
async function checkApiKey() {
    try {
        const res = await fetch("/api/provinces");
        if (!res.ok) throw new Error("Server error");
        const data = await res.json();
        if (Array.isArray(data) && data.length > 0) {
            setApiStatus(true, "API 正常");
        } else {
            setApiStatus(false, "数据库异常");
        }
    } catch (e) {
        setApiStatus(false, "请配置 DeepSeek API Key");
    }
}

function setApiStatus(ok, text) {
    const dot = apiStatus.querySelector(".status-dot");
    dot.className = "status-dot " + (ok ? "online" : "offline");
    dot.nextSibling.textContent = text;
}

// ===== Database =====
async function loadProvinces() {
    try {
        const res = await fetch("/api/provinces");
        const data = await res.json();
        const sel = document.getElementById("qProvince");
        if (Array.isArray(data)) {
            data.forEach(p => {
                const opt = document.createElement("option");
                opt.value = p;
                opt.textContent = p;
                sel.appendChild(opt);
            });
        }
    } catch (e) {}
}

async function loadDbStats() {
    try {
        const res = await fetch("/api/universities");
        const data = await res.json();
        if (Array.isArray(data)) {
            const tiers = {};
            data.forEach(u => {
                const t = u.tier || "其他";
                tiers[t] = (tiers[t] || 0) + 1;
            });
            let html = `<div>院校总数: ${data.length}</div>`;
            if (tiers["985/211/双一流"]) html += `<div>985高校: ${tiers["985/211/双一流"]}</div>`;
            if (tiers["211/双一流"]) html += `<div>211高校: ${tiers["211/双一流"]}</div>`;
            dbStats.innerHTML = html;
        }
    } catch (e) {}
}

// ===== Quick Query =====
async function quickRecommend() {
    const province = document.getElementById("qProvince").value;
    const track = document.getElementById("qTrack").value;
    const score = document.getElementById("qScore").value;
    if (!province || !track || !score) {
        alert("请选择省份、选科并输入分数");
        return;
    }
    try {
        const res = await fetch(`/api/recommend?province=${province}&track=${track}&score=${score}&year=2024`);
        const data = await res.json();
        let msg = `[快速查询] ${province} ${track} ${score}分\n\n`;
        if (data.reach && data.reach.length) {
            msg += "冲刺院校：\n" + data.reach.map(r => `- ${r.university}（${r.min_score}分）`).join("\n") + "\n\n";
        }
        if (data.match && data.match.length) {
            msg += "稳妥院校：\n" + data.match.map(r => `- ${r.university}（${r.min_score}分）`).join("\n") + "\n\n";
        }
        if (data.safety && data.safety.length) {
            msg += "保底院校：\n" + data.safety.map(r => `- ${r.university}（${r.min_score}分）`).join("\n");
        }
        // Send to chat
        document.getElementById("qScore").value = "";
        appendMessage("user", `帮我看看${province}${track}${score}分的推荐`);
        addTypingIndicator();
        try {
            const chatRes = await fetch("/api/chat", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({ session_id: sessionId, message: `我${province}考生，${track}，${score}分。请根据本地数据库给我推荐院校。数据库推荐：${msg}` }),
            });
            const chatData = await chatRes.json();
            removeTypingIndicator();
            if (chatData.content) {
                appendMessage("assistant", chatData.content);
            } else if (chatData.error) {
                appendMessage("assistant", "错误: " + chatData.error);
            }
        } catch (e) {
            removeTypingIndicator();
            appendMessage("assistant", "网络错误，请检查服务是否运行");
        }
    } catch (e) {
        appendMessage("assistant", "查询失败: " + e.message);
    }
}

// ===== Messages =====
function sendQuickMessage(text) {
    messageInput.value = text;
    sendBtn.disabled = false;
    sendMessage();
}

async function sendMessage() {
    const text = messageInput.value.trim();
    if (!text || isProcessing) return;

    messageInput.value = "";
    sendBtn.disabled = true;
    messageInput.style.height = "auto";

    appendMessage("user", text);
    addTypingIndicator();
    isProcessing = true;

    try {
        const res = await fetch("/api/chat", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ session_id: sessionId, message: text }),
        });
        const data = await res.json();
        removeTypingIndicator();
        if (data.content) {
            appendMessage("assistant", data.content);
            if (data.error) setApiStatus(false, "API 错误");
        } else if (data.error) {
            appendMessage("assistant", "⚠️ " + data.error);
            setApiStatus(false, "API Key 无效");
        }
    } catch (e) {
        removeTypingIndicator();
        appendMessage("assistant", "⚠️ 网络连接失败。请确保服务已启动。");
    } finally {
        isProcessing = false;
        sendBtn.disabled = !messageInput.value.trim();
    }
}

function appendMessage(role, content) {
    const welcome = chatMessages.querySelector(".welcome-message");
    if (welcome) welcome.remove();

    const div = document.createElement("div");
    div.className = `message ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    avatar.textContent = role === "user" ? "👤" : "🤖";

    const contentDiv = document.createElement("div");
    contentDiv.className = "message-content";

    if (role === "user") {
        contentDiv.textContent = content;
    } else {
        contentDiv.innerHTML = formatMessage(content);
    }

    div.appendChild(avatar);
    div.appendChild(contentDiv);
    chatMessages.appendChild(div);
    scrollToBottom();
}

function formatMessage(text) {
    // Escape HTML first
    text = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    // Bold **text**
    text = text.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
    // Newlines to <br>
    text = text.replace(/\n/g, "<br>");
    return text;
}

function addTypingIndicator() {
    removeTypingIndicator();
    const div = document.createElement("div");
    div.className = "typing-indicator";
    div.id = "typingIndicator";
    div.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="typing-dots"><span></span><span></span><span></span></div>
    `;
    chatMessages.appendChild(div);
    scrollToBottom();
}

function removeTypingIndicator() {
    const el = document.getElementById("typingIndicator");
    if (el) el.remove();
}

function scrollToBottom() {
    setTimeout(() => {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }, 50);
}

// ===== Reset =====
async function resetChat() {
    try {
        await fetch("/api/reset", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ session_id: sessionId }),
        });
    } catch (e) {}
    chatMessages.innerHTML = `
        <div class="welcome-message">
            <div class="welcome-icon">&#128218;</div>
            <h2>你好！我是智愿助手</h2>
            <p>我是你的专属高考志愿填报顾问。请告诉我你的情况，我来帮你找到最适合的大学！</p>
            <div class="welcome-hints">
                <div class="hint-card" onclick="sendQuickMessage('我考了600分，选的是物理类')">
                    <span class="hint-icon">&#128202;</span>
                    <span>我是物理类考生</span>
                </div>
                <div class="hint-card" onclick="sendQuickMessage('我是历史类考生，想学法律')">
                    <span class="hint-icon">&#128218;</span>
                    <span>我想学文科专业</span>
                </div>
                <div class="hint-card" onclick="sendQuickMessage('你能帮我介绍一下报志愿的流程吗')">
                    <span class="hint-icon">&#128161;</span>
                    <span>报志愿流程介绍</span>
                </div>
            </div>
        </div>
    `;
    sessionId = "session_" + Date.now() + "_" + Math.random().toString(36).slice(2, 8);
}

// ===== Sidebar Toggle =====
function toggleSidebar() {
    document.getElementById("sidebar").classList.toggle("open");
}
