"use strict";

/* ------------------------------------------------------------------ 基础工具 */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const SETTINGS_KEY = "moa-settings";
const API_KEY_STORAGE = "moa-api-key";

function readStoredKey() {
  try {
    return (localStorage.getItem(API_KEY_STORAGE) || "").trim();
  } catch (error) {
    return "";
  }
}

let userKey = readStoredKey();

const savedSettings = (() => {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch (error) {
    return null;
  }
})();

let settings =
  savedSettings && typeof savedSettings === "object"
    ? {
        model: String(savedSettings.model || "deepseek-flash"),
        thinking: savedSettings.thinking !== false,
      }
    : { model: "deepseek-flash", thinking: true };

function saveSettings() {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch (error) {
    /* localStorage 不可用时忽略 */
  }
}

function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => element.classList.remove("show"), 6000);
}

async function postJson(path, body) {
  let response;
  try {
    const headers = { "Content-Type": "application/json" };
    if (userKey) {
      headers["X-DeepSeek-Key"] = userKey;
    }
    response = await fetch(path, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });
  } catch (error) {
    throw new Error("无法连接本地服务，请确认程序仍在运行。");
  }
  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    /* 非 JSON 响应 */
  }
  if (!response.ok) {
    throw new Error((data && data.error) || `请求失败（${response.status}）`);
  }
  return data || {};
}

function errorBox(message) {
  const box = document.createElement("div");
  box.className = "error-box";
  box.textContent = message;
  return box;
}

/* ------------------------------------------------------------------ Markdown / LaTeX 渲染 */

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatInlineSegment(segment) {
  let text = escapeHtml(segment);
  text = text.replace(/`([^`]+)`/g, "<code>$1</code>");
  text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return text;
}

/** 行内渲染：保护 $...$ / \(...\) 等数学片段不被 Markdown 规则破坏。 */
function renderInline(value) {
  const pattern = /(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$[^$\n]*?\$)/g;
  let result = "";
  let lastIndex = 0;
  for (const match of String(value).matchAll(pattern)) {
    result += formatInlineSegment(value.slice(lastIndex, match.index));
    result += escapeHtml(match[0]);
    lastIndex = match.index + match[0].length;
  }
  result += formatInlineSegment(String(value).slice(lastIndex));
  return result;
}

function appendMarkdownBlock(container, text) {
  const lines = String(text).replace(/\r\n/g, "\n").split("\n");
  let list = null;

  const flushList = () => {
    if (list) {
      container.appendChild(list.element);
      list = null;
    }
  };

  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (trimmed.startsWith("```")) {
      flushList();
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      i += 1;
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      code.textContent = codeLines.join("\n");
      pre.appendChild(code);
      container.appendChild(pre);
      continue;
    }

    if (!trimmed) {
      flushList();
      i += 1;
      continue;
    }

    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
    if (heading) {
      flushList();
      const level = Math.min(heading[1].length + 2, 6);
      const element = document.createElement(`h${level}`);
      element.innerHTML = renderInline(heading[2].trim());
      container.appendChild(element);
      i += 1;
      continue;
    }

    if (/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line)) {
      flushList();
      container.appendChild(document.createElement("hr"));
      i += 1;
      continue;
    }

    const unordered = line.match(/^\s*[-*+]\s+(.*)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (unordered || ordered) {
      const type = unordered ? "ul" : "ol";
      if (!list || list.type !== type) {
        flushList();
        list = { type, element: document.createElement(type) };
      }
      const item = document.createElement("li");
      item.innerHTML = renderInline(unordered ? unordered[1] : ordered[1]);
      list.element.appendChild(item);
      i += 1;
      continue;
    }

    const quote = line.match(/^\s{0,3}>\s?(.*)$/);
    if (quote) {
      flushList();
      const blockquote = document.createElement("blockquote");
      blockquote.innerHTML = renderInline(quote[1]);
      container.appendChild(blockquote);
      i += 1;
      continue;
    }

    flushList();
    const paragraph = document.createElement("p");
    paragraph.innerHTML = renderInline(line);
    container.appendChild(paragraph);
    i += 1;
  }
  flushList();
}

function renderRich(container, text) {
  container.innerHTML = "";
  const source = String(text || "").replace(/\r\n/g, "\n");
  const displayPattern = /(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\])/g;
  let lastIndex = 0;

  for (const match of source.matchAll(displayPattern)) {
    if (match.index > lastIndex) {
      appendMarkdownBlock(container, source.slice(lastIndex, match.index));
    }
    const math = document.createElement("div");
    math.className = "rich-math";
    math.textContent = match[0];
    container.appendChild(math);
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < source.length) {
    appendMarkdownBlock(container, source.slice(lastIndex));
  }

  if (typeof window.renderMathInElement === "function") {
    try {
      window.renderMathInElement(container, {
        delimiters: [
          { left: "$$", right: "$$", display: true },
          { left: "\\[", right: "\\]", display: true },
          { left: "\\(", right: "\\)", display: false },
          { left: "$", right: "$", display: false },
        ],
        throwOnError: false,
      });
    } catch (error) {
      console.warn("KaTeX 渲染失败", error);
    }
  }
}

/* ------------------------------------------------------------------ 状态与选项 */

const state = {
  imageData: null,
  imageName: "",
  history: [],
  problemKey: null,
  busy: false,
};

const hintButtons = $$(".hint-btn");
const KIND_LABEL = { theorem: "用到的定理", idea: "思路", answer: "答案" };
const KIND_BADGE = { theorem: "用到的定理", idea: "思路提示", answer: "答案提示" };

function updateSequence() {
  ["theorem", "idea", "answer"].forEach((kind) => {
    const count = state.history.filter((item) => item.kind === kind).length;
    const element = document.getElementById(`seq-${kind}`);
    if (element) element.textContent = `第 ${count + 1} 次`;
  });
}

function resetHintOutput() {
  const output = $("#hint-output");
  output.innerHTML = "";
  const empty = document.createElement("div");
  empty.className = "empty";
  empty.id = "hint-empty";
  empty.innerHTML =
    '<div class="empty-icon">✍️</div><p>选一个提示层级开始吧。建议先拿「用到的定理」，再要「思路」，最后才看「答案」。</p>';
  output.appendChild(empty);
}

function removeHintEmpty() {
  $$("#hint-output .empty").forEach((element) => element.remove());
}

function resetHints() {
  state.history = [];
  state.problemKey = null;
  resetHintOutput();
  updateSequence();
}

function buildProblemKey(text, image) {
  const imagePart = image ? `|${image.length}|${image.slice(-80)}` : "|";
  return text + imagePart;
}

function showLoading(container, message) {
  const line = document.createElement("div");
  line.className = "loading-line";
  const spinner = document.createElement("span");
  spinner.className = "spinner";
  const label = document.createElement("span");
  label.textContent = message;
  line.append(spinner, label);
  container.appendChild(line);
  return line;
}

/* ------------------------------------------------------------------ 分级提示 */

function appendHintCard(entry, sequence) {
  const card = document.createElement("article");
  card.className = "card answer-card";

  const head = document.createElement("div");
  head.className = "answer-head";
  const badge = document.createElement("span");
  badge.className = `badge ${entry.kind}`;
  badge.textContent = KIND_BADGE[entry.kind] || "提示";
  const seq = document.createElement("span");
  seq.className = "answer-seq";
  seq.textContent = `第 ${sequence} 次`;
  head.append(badge, seq);

  const body = document.createElement("div");
  body.className = "rich";
  renderRich(body, entry.text);

  card.append(head, body);
  $("#hint-output").appendChild(card);
}

async function requestHint(kind) {
  if (state.busy) return;
  const text = $("#hint-text").value.trim();
  const image = state.imageData;
  if (!text && !image) {
    toast("请先输入题目文字或上传题目图片");
    return;
  }

  const problemKey = buildProblemKey(text, image);
  if (state.problemKey && state.problemKey !== problemKey) {
    resetHints();
    toast("题目已更改，之前的提示已清空");
  }
  state.problemKey = problemKey;

  state.busy = true;
  hintButtons.forEach((button) => {
    button.disabled = true;
    if (button.dataset.kind === kind) button.classList.add("loading");
  });
  $$("#hint-output .error-box").forEach((element) => element.remove());

  const output = $("#hint-output");
  const loading = showLoading(output, "正在思考，请稍候…");
  try {
    const data = await postJson("api/hint", {
      text,
      image: image || "",
      kind,
      history: state.history,
      model: settings.model,
      thinking: settings.thinking,
    });
    if (data.model_fallback) {
      toast("图片题已自动使用支持视觉的 DeepSeek Flash 模型");
    }
    const entry = { kind, text: data.reply || "" };
    state.history.push(entry);
    loading.remove();
    removeHintEmpty();
    const sequence = state.history.filter((item) => item.kind === kind).length;
    appendHintCard(entry, sequence);
    updateSequence();
    const cards = $$("#hint-output .answer-card");
    if (cards.length) cards[cards.length - 1].scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    loading.remove();
    output.appendChild(errorBox(error.message || "请求失败，请重试。"));
    toast(error.message || "请求失败，请重试。");
  } finally {
    state.busy = false;
    hintButtons.forEach((button) => {
      button.disabled = false;
      button.classList.remove("loading");
    });
  }
}

/* ------------------------------------------------------------------ 图片上传与识别 */

function readFileAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("读取图片失败"));
    reader.readAsDataURL(file);
  });
}

function loadImageElement(source) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("图片无法解析"));
    image.src = source;
  });
}

async function shrinkImage(file) {
  const original = await readFileAsDataURL(file);
  const image = await loadImageElement(original);
  const maxSide = 1600;
  const scale = Math.min(1, maxSide / Math.max(image.naturalWidth, image.naturalHeight));
  const needsConvert = scale < 1 || original.length > 3.5 * 1024 * 1024;
  if (!needsConvert) return original;

  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
  const context = canvas.getContext("2d");
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.9);
}

function clearImage() {
  state.imageData = null;
  state.imageName = "";
  $("#hint-image").value = "";
  const preview = $("#image-preview");
  const previewImage = $("#image-preview-img");
  preview.classList.add("hidden");
  previewImage.removeAttribute("src");
  $("#image-name").textContent = "";
  $("#transcribe-btn").disabled = true;
  $("#clear-image-btn").classList.add("hidden");
}

async function handleImageFile(event) {
  const file = event.target.files && event.target.files[0];
  event.target.value = "";
  if (!file) return;
  const allowed = ["image/png", "image/jpeg", "image/webp", "image/gif"];
  if (!allowed.includes(file.type)) {
    toast("仅支持 JPG / PNG / WebP / GIF 图片");
    return;
  }
  if (file.size > 25 * 1024 * 1024) {
    toast("图片过大，请压缩到 25MB 以内");
    return;
  }
  try {
    toast("正在处理图片…");
    const dataUrl = await shrinkImage(file);
    state.imageData = dataUrl;
    state.imageName = file.name;
    $("#image-preview-img").src = dataUrl;
    $("#image-preview").classList.remove("hidden");
    $("#image-name").textContent = file.name;
    $("#transcribe-btn").disabled = false;
    $("#clear-image-btn").classList.remove("hidden");
  } catch (error) {
    toast(error.message || "图片处理失败");
  }
}

async function transcribeImage() {
  if (!state.imageData) {
    toast("请先上传题目图片");
    return;
  }
  const button = $("#transcribe-btn");
  if (button.disabled) return;
  button.disabled = true;
  button.classList.add("loading");
  try {
    const data = await postJson("api/transcribe", { image: state.imageData });
    const textarea = $("#hint-text");
    if (textarea.value.trim() && !window.confirm("识别结果会替换当前题目文字，是否继续？")) {
      return;
    }
    textarea.value = data.text || "";
    toast("识别完成，请校对文字");
  } catch (error) {
    toast(error.message || "识别失败");
  } finally {
    button.disabled = false;
    button.classList.remove("loading");
  }
}

/* ------------------------------------------------------------------ 题库：检索与原创 */

function collectKeywords() {
  const theorems = $$(".theorem-kw")
    .map((input) => input.value.trim())
    .filter(Boolean);
  const ideas = $$(".idea-kw")
    .map((input) => input.value.trim())
    .filter(Boolean);
  return { theorems, ideas };
}

function problemCard(problem, { original = false } = {}) {
  const card = document.createElement("article");
  card.className = "card problem-card" + (original ? " original-card" : "");

  const meta = document.createElement("div");
  meta.className = "problem-meta";
  const addMeta = (text, className) => {
    if (!text) return;
    const span = document.createElement("span");
    if (className) span.className = className;
    span.textContent = text;
    meta.appendChild(span);
  };
  if (original) {
    addMeta("AI 原创题", "badge warn");
    addMeta(problem.difficulty || "");
  } else {
    addMeta(problem.source || "");
    addMeta(problem.year ? `${problem.year} 年` : "");
    addMeta(problem.difficulty || "");
  }
  card.appendChild(meta);

  if (original && problem.title) {
    const title = document.createElement("h3");
    title.style.margin = "0 0 8px";
    title.style.fontSize = "16px";
    title.textContent = problem.title;
    card.appendChild(title);
  }

  const statement = document.createElement("div");
  statement.className = "rich problem-statement";
  renderRich(statement, problem.statement || "");
  card.appendChild(statement);

  const tags = [...(problem.theorems || []), ...(problem.ideas || [])];
  if (tags.length) {
    const row = document.createElement("div");
    row.className = "tag-row";
    tags.forEach((tag) => {
      const chip = document.createElement("span");
      chip.className = "tag";
      chip.textContent = tag;
      row.appendChild(chip);
    });
    card.appendChild(row);
  }

  if (problem.reason) {
    const reason = document.createElement("p");
    reason.className = "reason";
    reason.textContent = `相关度：${problem.reason}`;
    card.appendChild(reason);
  }

  if (problem.answer || problem.solution) {
    const details = document.createElement("details");
    details.className = "solution";
    const summary = document.createElement("summary");
    summary.textContent = "查看答案与解析";
    details.appendChild(summary);

    if (problem.answer) {
      const answer = document.createElement("div");
      answer.className = "rich";
      renderRich(answer, `**答案：** ${problem.answer}`);
      details.appendChild(answer);
    }
    if (problem.solution) {
      const solution = document.createElement("div");
      solution.className = "rich";
      renderRich(solution, `**解析：**\n\n${problem.solution}`);
      details.appendChild(solution);
    }
    card.appendChild(details);
  }

  if (original) {
    if (problem.verification) {
      const check = document.createElement("div");
      check.className = "rich";
      check.style.marginTop = "12px";
      renderRich(check, `**自检说明：** ${problem.verification}`);
      card.appendChild(check);
    }
    const caution = document.createElement("p");
    caution.className = "caution";
    caution.textContent = "AI 原创题未经人工审核，条件或答案可能有误，请自行验算后再使用。";
    card.appendChild(caution);
  }

  return card;
}

function renderSearchResults(data) {
  const output = $("#bank-output");
  output.innerHTML = "";
  const results = Array.isArray(data.results) ? data.results : [];

  if (data.message) {
    const box = document.createElement("div");
    box.className = "card";
    const paragraph = document.createElement("p");
    paragraph.style.margin = "0";
    paragraph.textContent = data.message;
    box.appendChild(paragraph);
    output.appendChild(box);
  }

  if (!results.length) return;

  const title = document.createElement("div");
  title.className = "result-title";
  const heading = document.createElement("h2");
  heading.textContent = `检索结果（${results.length} 道）`;
  title.appendChild(heading);
  output.appendChild(title);

  results.forEach((problem) => output.appendChild(problemCard(problem)));
}

async function runSearch() {
  const { theorems, ideas } = collectKeywords();
  if (!theorems.length && !ideas.length) {
    toast("请至少输入一个定理或数学思想");
    return;
  }
  const button = $("#search-btn");
  if (button.disabled) return;
  button.disabled = true;
  button.classList.add("loading");
  const output = $("#bank-output");
  output.innerHTML = "";
  showLoading(output, "正在检索题库，请稍候…");
  try {
    const data = await postJson("api/search", {
      theorems,
      ideas,
      top_k: Number($("#top-k").value),
      model: settings.model,
      thinking: settings.thinking,
    });
    renderSearchResults(data);
  } catch (error) {
    output.innerHTML = "";
    output.appendChild(errorBox(error.message || "检索失败"));
    toast(error.message || "检索失败");
  } finally {
    button.disabled = false;
    button.classList.remove("loading");
  }
}

async function runOriginal() {
  const { theorems, ideas } = collectKeywords();
  if (!theorems.length && !ideas.length) {
    toast("请至少输入一个定理或数学思想");
    return;
  }
  let difficulty = $("#difficulty-select").value;
  if (difficulty === "__custom__") {
    difficulty = $("#custom-difficulty").value.trim();
    if (!difficulty) {
      toast("请输入自定义难度要求");
      $("#custom-difficulty").focus();
      return;
    }
  }
  const button = $("#original-btn");
  if (button.disabled) return;
  button.disabled = true;
  button.classList.add("loading");
  const output = $("#bank-output");
  output.innerHTML = "";
  showLoading(output, "正在原创命题，可能需要稍等片刻…");
  try {
    const data = await postJson("api/original", {
      theorems,
      ideas,
      difficulty,
      model: settings.model,
      thinking: settings.thinking,
    });
    output.innerHTML = "";
    output.appendChild(problemCard(data.problem || {}, { original: true }));
  } catch (error) {
    output.innerHTML = "";
    output.appendChild(errorBox(error.message || "原创题生成失败"));
    toast(error.message || "原创题生成失败");
  } finally {
    button.disabled = false;
    button.classList.remove("loading");
  }
}

/* ------------------------------------------------------------------ 初始化 */

async function loadStatus() {
  try {
    const response = await fetch("api/status");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "状态获取失败");

    const select = $("#model-select");
    const models = Array.isArray(data.models) ? data.models : [];
    if (!select.options.length) {
      models.forEach((model) => {
        const option = document.createElement("option");
        option.value = model.id;
        option.textContent = model.label;
        select.appendChild(option);
      });
    }
    const modelIds = models.map((model) => model.id);
    if (modelIds.length && !modelIds.includes(settings.model)) {
      settings.model = modelIds.includes(data.model) ? data.model : modelIds[0];
    }
    if (!savedSettings) {
      settings.model = modelIds.includes(data.model) ? data.model : settings.model;
      settings.thinking = Boolean(data.thinking_default);
    }
    select.value = settings.model;
    $("#thinking-toggle").checked = settings.thinking;

    const bankStat = $("#bank-stat");
    if (data.bank_error) {
      bankStat.textContent = "题库有误";
    } else {
      bankStat.textContent = `题库：${data.bank_size} 题`;
    }

    const keyInput = $("#api-key-input");
    if (keyInput) keyInput.value = userKey;

    const hasKey = Boolean(userKey) || Boolean(data.key_configured);
    const pill = $("#status-pill");
    const statusText = $("#status-text");
    pill.classList.toggle("ok", hasKey);
    pill.classList.toggle("err", !hasKey);
    statusText.textContent = userKey
      ? "DeepSeek 已配置（浏览器 Key）"
      : data.key_configured
        ? "DeepSeek 已配置"
        : "未配置 API Key";

    const banner = $("#key-banner");
    if (!hasKey) {
      banner.classList.remove("hidden");
      banner.innerHTML =
        "还没有配置 DeepSeek API Key：点击右上角「设置」填写你的 Key（只保存在当前浏览器）；或者把 <code>.env.example</code> 复制为 <code>.env</code>、填入 <code>DEEPSEEK_API_KEY</code> 后重启程序。";
      const details = document.querySelector(".settings");
      if (details) details.open = true;
    } else {
      banner.classList.add("hidden");
    }
  } catch (error) {
    const pill = $("#status-pill");
    const statusText = $("#status-text");
    pill.classList.remove("ok");
    pill.classList.add("err");
    statusText.textContent = "后端未连接";
  }
}

/* ------------------------------------------------------------------ 关键词表 */

const keywordState = { entries: [] };

function switchTab(panelId) {
  $$(".tab").forEach((tab) => {
    const active = tab.dataset.panel === panelId;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  $$(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === panelId);
  });
}

function populateKeywordDatalists(entries) {
  const theoremOptions = $("#theorem-options");
  const ideaOptions = $("#idea-options");
  theoremOptions.innerHTML = "";
  ideaOptions.innerHTML = "";
  const seen = new Set();
  entries.forEach((entry) => {
    if (entry.type === "method") {
      const option = document.createElement("option");
      option.value = entry.name;
      if (entry.en) option.label = entry.en;
      ideaOptions.appendChild(option);
      return;
    }
    if (seen.has(entry.name)) return;
    seen.add(entry.name);
    const option = document.createElement("option");
    option.value = entry.name;
    option.label = [entry.en, entry.year].filter(Boolean).join(" · ");
    theoremOptions.appendChild(option);
  });
}

function populateKeywordCategories(entries) {
  const select = $("#keyword-category");
  const current = select.value;
  const categories = [];
  entries.forEach((entry) => {
    if (!categories.includes(entry.category)) categories.push(entry.category);
  });
  select.innerHTML = "";
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "全部分类";
  select.appendChild(all);
  categories.forEach((category) => {
    const option = document.createElement("option");
    option.value = category;
    option.textContent = category;
    select.appendChild(option);
  });
  if (categories.includes(current)) select.value = current;
}

function keywordMatches(entry, query) {
  if (!query) return true;
  const haystack = [entry.name, entry.en, entry.category, entry.year].join(" ").toLowerCase();
  return haystack.includes(query);
}

function renderKeywordList() {
  const list = $("#keyword-list");
  list.innerHTML = "";
  const query = $("#keyword-search").value.trim().toLowerCase();
  const type = $("#keyword-type").value;
  const category = $("#keyword-category").value;

  const filtered = keywordState.entries.filter((entry) => {
    if (type && entry.type !== type) return false;
    if (category && entry.category !== category) return false;
    return keywordMatches(entry, query);
  });

  if (!filtered.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.innerHTML = '<div class="empty-icon">🔍</div><p>没有匹配的关键词。</p>';
    list.appendChild(empty);
    return;
  }

  const groups = new Map();
  filtered.forEach((entry) => {
    if (!groups.has(entry.category)) groups.set(entry.category, []);
    groups.get(entry.category).push(entry);
  });

  groups.forEach((entries, categoryName) => {
    const section = document.createElement("section");
    section.className = "keyword-group";

    const head = document.createElement("div");
    head.className = "keyword-group-head";
    const heading = document.createElement("h3");
    heading.textContent = categoryName;
    const count = document.createElement("span");
    count.className = "muted";
    count.textContent = `${entries.length} 条`;
    head.append(heading, count);
    section.appendChild(head);

    const grid = document.createElement("div");
    grid.className = "keyword-grid";
    entries.forEach((entry) => {
      const card = document.createElement("article");
      card.className = "keyword-card";

      const main = document.createElement("div");
      main.className = "keyword-main";
      const name = document.createElement("strong");
      name.className = "keyword-name";
      name.textContent = entry.name;
      main.appendChild(name);
      if (entry.en) {
        const en = document.createElement("span");
        en.className = "keyword-en";
        en.textContent = entry.en;
        main.appendChild(en);
      }
      card.appendChild(main);

      const meta = document.createElement("div");
      meta.className = "keyword-meta";
      const tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = entry.category;
      meta.appendChild(tag);
      if (entry.year) {
        const year = document.createElement("span");
        year.textContent = entry.year;
        meta.appendChild(year);
      }
      const fill = document.createElement("button");
      fill.type = "button";
      fill.className = "btn ghost keyword-fill";
      fill.dataset.keyword = entry.name;
      fill.dataset.type = entry.type;
      fill.textContent = "填入";
      meta.appendChild(fill);
      card.appendChild(meta);

      grid.appendChild(card);
    });

    section.appendChild(grid);
    list.appendChild(section);
  });
}

function fillKeyword(name, type) {
  const selector = type === "method" ? ".idea-kw" : ".theorem-kw";
  const inputs = $$(selector);
  const target = inputs.find((input) => !input.value.trim());
  if (!target) {
    toast(
      type === "method"
        ? "数学思想已有 2 个，请先清空一个输入框"
        : "定理已有 3 个，请先清空一个输入框"
    );
    return;
  }
  target.value = name;
  switchTab("panel-bank");
  target.focus();
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  toast(`已填入：${name}`);
}

async function loadKeywords() {
  const list = $("#keyword-list");
  try {
    const response = await fetch("api/keywords");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "关键词表加载失败");
    keywordState.entries = Array.isArray(data.entries) ? data.entries : [];
    populateKeywordDatalists(keywordState.entries);
    populateKeywordCategories(keywordState.entries);
    const counts = data.counts || {};
    const total = counts.total || keywordState.entries.length;
    $("#keyword-stat").textContent = `关键词：${total} 条`;
    renderKeywordList();
  } catch (error) {
    list.innerHTML = "";
    list.appendChild(errorBox(error.message || "关键词表加载失败"));
    $("#keyword-stat").textContent = "加载失败";
  }
}

function bindEvents() {
  $$(".tab").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.panel));
  });

  $("#model-select").addEventListener("change", (event) => {
    settings.model = event.target.value;
    saveSettings();
  });
  $("#thinking-toggle").addEventListener("change", (event) => {
    settings.thinking = event.target.checked;
    saveSettings();
  });
  $("#save-key-btn").addEventListener("click", () => {
    const value = $("#api-key-input").value.trim();
    if (!value) {
      toast("请先输入你的 DeepSeek API Key");
      return;
    }
    if (/\s/.test(value)) {
      toast("API Key 中不能包含空格");
      return;
    }
    userKey = value;
    try {
      localStorage.setItem(API_KEY_STORAGE, value);
    } catch (error) {
      toast("浏览器无法保存 Key，请检查隐私模式设置");
    }
    toast("API Key 已保存到当前浏览器");
    loadStatus();
  });
  $("#clear-key-btn").addEventListener("click", () => {
    userKey = "";
    try {
      localStorage.removeItem(API_KEY_STORAGE);
    } catch (error) {
      /* 忽略 */
    }
    $("#api-key-input").value = "";
    toast("已清除浏览器中的 API Key");
    loadStatus();
  });

  hintButtons.forEach((button) => {
    button.addEventListener("click", () => requestHint(button.dataset.kind));
  });
  $("#hint-image").addEventListener("change", handleImageFile);
  $("#transcribe-btn").addEventListener("click", transcribeImage);
  $("#clear-image-btn").addEventListener("click", clearImage);
  $("#clear-problem-btn").addEventListener("click", () => {
    $("#hint-text").value = "";
    clearImage();
    resetHints();
    toast("已清空本题与全部提示");
  });

  $("#search-btn").addEventListener("click", runSearch);
  $("#original-btn").addEventListener("click", runOriginal);
  $("#difficulty-select").addEventListener("change", (event) => {
    const custom = event.target.value === "__custom__";
    $("#custom-difficulty").classList.toggle("hidden", !custom);
    if (custom) $("#custom-difficulty").focus();
  });

  $("#keyword-search").addEventListener("input", renderKeywordList);
  $("#keyword-type").addEventListener("change", renderKeywordList);
  $("#keyword-category").addEventListener("change", renderKeywordList);
  $("#keyword-list").addEventListener("click", (event) => {
    const button = event.target.closest(".keyword-fill");
    if (!button) return;
    fillKeyword(button.dataset.keyword || "", button.dataset.type || "theorem");
  });
}

function init() {
  bindEvents();
  updateSequence();
  loadStatus();
  loadKeywords();
}

init();
