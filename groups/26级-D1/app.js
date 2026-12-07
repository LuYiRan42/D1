// 前端只做三件事：读状态、发问题、把结果贴到页面上。没有框架。
const $ = (id) => document.getElementById(id);
const MODE_TEXT = {
  llm: (model) => `模式：调用模型${model ? "（" + model + "）" : ""}`,
  extractive: () => "模式：离线抽取（没设 LLM_API_KEY，用原文回答）",
};

function setStatus(state) {
  const el = $("status");
  if (!state) {
    el.textContent = "连不上服务器，确认 python server.py 还在跑";
    el.classList.add("warn");
    return;
  }
  el.classList.toggle("warn", !state.ready);
  el.textContent = state.ready
    ? `索引 ${state.files} 个文件 · ${state.mode === "llm" ? "模型已就绪" : "离线抽取"}`
    : "缺少 index.json，先跑 minisearch.py index docs/";
  const mode = MODE_TEXT[state.mode] || (() => "");
  $("footer-mode").textContent = mode(state.model);
}

async function loadStatus() {
  try {
    const resp = await fetch("/api/status");
    setStatus(await resp.json());
  } catch (e) {
    setStatus(null);
  }
}

function showError(message) {
  $("result").hidden = true;
  const box = $("error");
  box.textContent = message;
  box.hidden = false;
}

function render(data) {
  $("error").hidden = true;
  $("answer").textContent = data.answer;

  const sources = $("sources");
  sources.innerHTML = "";
  if (data.sources && data.sources.length) {
    sources.append(Object.assign(document.createElement("b"), { textContent: "来源" }));
    for (const ref of data.sources) {
      const tag = document.createElement("span");
      tag.textContent = ref;
      sources.append(tag);
    }
  }

  const bits = [];
  if (typeof data.latency === "number") bits.push(`${data.latency.toFixed(2)} 秒`);
  if (data.tokens && data.tokens.prompt != null) {
    bits.push(`tokens ${data.tokens.prompt} + ${data.tokens.completion}`);
  }
  if (data.mode === "extractive") bits.push("离线抽取（未调用模型）");
  $("meta").textContent = bits.join(" · ");
  $("result").hidden = false;
}

async function ask(question) {
  if (!question.trim()) return;
  const button = $("submit");
  button.disabled = true;
  button.textContent = "检索中…";
  try {
    const resp = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      showError(data.error || `请求失败（HTTP ${resp.status}）`);
      return;
    }
    render(data);
  } catch (e) {
    showError("请求没发出去：" + e.message);
  } finally {
    button.disabled = false;
    button.textContent = "提问";
  }
}

$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask($("question").value);
});

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => {
    $("question").value = chip.textContent;
    ask(chip.textContent);
  });
}

loadStatus();
