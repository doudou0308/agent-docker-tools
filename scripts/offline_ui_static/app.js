"use strict";

const $ = (id) => document.getElementById(id);
const sessionKey = location.hash.slice(1) || sessionStorage.getItem("adt-session") || "";
if (location.hash) {
  sessionStorage.setItem("adt-session", sessionKey);
  history.replaceState(null, "", location.pathname);
}

let activeWorkspace = "";
let limit = 8;
let promptLimit = 4096;
let busy = false;
let closed = true;
let currentReport = "";
let currentEvidence = null;

async function api(endpoint, body) {
  const request = { headers: { "X-ADT-Session": sessionKey } };
  if (body !== undefined) {
    request.method = "POST";
    request.headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(endpoint, request);
  } catch {
    throw new Error("本机界面服务不可用，请重新打开启动器。");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `请求失败 (${response.status})`);
  return data;
}

function setStatus(text, state = "ready") {
  $("status").textContent = text;
  $("status").dataset.state = state;
}

function showError(message = "") {
  $("error").textContent = message;
  $("error").hidden = !message;
}

function selected() {
  return Array.from($("files").querySelectorAll("input:checked"), (input) => input.value);
}

function setBusy(value) {
  busy = value;
  for (const id of ["workspace", "load", "quit", "kali", "prompt", "evidence", "run"]) $(id).disabled = busy || closed;
  for (const input of $("files").querySelectorAll("input")) input.disabled = busy || closed;
}

function sizeText(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / 1048576).toFixed(1)} MiB`;
}

function renderFiles(files) {
  $("files").replaceChildren();
  $("selected-count").textContent = `已选 0 / ${limit}`;
  for (const file of files) {
    const row = document.createElement("label");
    row.className = "file-row";
    row.title = file.name;
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = file.name;
    const name = document.createElement("span");
    name.className = "file-name";
    name.textContent = file.name;
    const size = document.createElement("span");
    size.className = "file-size";
    size.textContent = sizeText(file.size);
    row.append(input, name, size);
    $("files").append(row);
  }
}

async function loadWorkspace() {
  setBusy(true);
  showError();
  setStatus("载入目录中", "busy");
  try {
    const data = await api("/api/workspace", { workspace: $("workspace").value });
    activeWorkspace = data.workspace;
    $("workspace").value = data.workspace;
    $("workspace-info").textContent = data.files.length
      ? `顶层共 ${data.files.length} 个文件。勾选需要核对的附件。`
      : "目录顶层没有普通文件。可更换目录或只提交题面。";
    renderFiles(data.files);
    setStatus("界面就绪");
  } catch (error) {
    activeWorkspace = "";
    renderFiles([]);
    $("workspace-info").textContent = "请检查目录路径，或只提交题面。";
    showError(error.message);
    setStatus("载入失败", "error");
  } finally {
    setBusy(false);
  }
}

function displayReport(data) {
  currentReport = data.report;
  currentEvidence = data.evidence;
  $("save-evidence").disabled = false;
  const report = $("report");
  report.replaceChildren();
  const content = document.createDocumentFragment();
  let code = [];
  let diagnostics;
  function flushCode() {
    if (!code.length) return;
    const element = document.createElement("pre");
    element.textContent = code.join("\n");
    content.append(element);
    code = [];
  }
  for (const line of currentReport.split("\n")) {
    if (line.startsWith("    ")) {
      code.push(line.slice(4));
      continue;
    }
    flushCode();
    if (!line || line.startsWith("# ")) continue;
    if (line === "**模型调用诊断**") {
      diagnostics = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "模型调用诊断";
      diagnostics.append(summary);
      continue;
    }
    if (diagnostics && line.startsWith("- ") && !content.childElementCount) {
      const metric = document.createElement("p");
      metric.textContent = line.slice(2);
      diagnostics.append(metric);
      continue;
    }
    if (line.startsWith("本机模型 `") && !content.childElementCount) continue;
    const heading = /^(#{2,3}) (.*)$/.exec(line);
    const element = document.createElement(heading ? (heading[1].length === 2 ? "h3" : "h4") : "p");
    element.textContent = (heading ? heading[2] : line).replace(/\\([\\`*_\[\]()!#+=.~-])/g, "$1")
      .replace(/&(amp|lt|gt);/g, (_, entity) => ({ amp: "&", lt: "<", gt: ">" })[entity]);
    content.append(element);
  }
  flushCode();
  if (diagnostics) content.append(diagnostics);
  report.append(content);
  report.hidden = false;
  $("placeholder").hidden = true;
  $("elapsed").classList.toggle("partial", data.partial);
  $("elapsed").textContent = `用时 ${data.seconds.toFixed(1)} 秒 · ${data.partial
    ? (data.modelFailed ? "模型分析失败，已生成静态部分报告。" : "部分材料无法读取或复核，请查阅缺失信息。") : "分析完成"}`;
  if (matchMedia("(max-width: 800px)").matches) $("result-title").scrollIntoView();
  $("copy").disabled = false;
  $("save").disabled = false;
}

$("workspace-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!busy && !closed) loadWorkspace();
});

$("workspace").addEventListener("input", () => {
  if ($("workspace").value.trim() === activeWorkspace) return;
  activeWorkspace = "";
  renderFiles([]);
  $("workspace-info").textContent = "按 Enter 或点击载入目录。";
});

$("files").addEventListener("change", (event) => {
  if (selected().length > limit) {
    event.target.checked = false;
    showError(`每次最多选择 ${limit} 个样本。`);
  } else {
    showError();
  }
  $("selected-count").textContent = `已选 ${selected().length} / ${limit}`;
});

function boundedText(id) {
  // Keep the truncation signal without splitting a UTF-16 surrogate pair.
  return $(id).value.slice(0, promptLimit + 2).replace(/[\uD800-\uDBFF]$/, "");
}

$("analysis-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy || closed) return;
  const samples = selected();
  const kali = $("kali").checked;
  if (kali && !samples.length) {
    showError("使用 Kali 复核时请先选择附件。");
    return;
  }
  setBusy(true);
  showError();
  setStatus("分析中", "busy");
  const start = Date.now();
  const elapsed = $("elapsed");
  elapsed.hidden = false;
  elapsed.classList.remove("partial");
  const tick = () => {
    const seconds = Math.floor((Date.now() - start) / 1000);
    elapsed.textContent = `正在整理证据并请求本机模型，已用 ${seconds} 秒。` +
      (currentReport ? "下方仍显示上次报告。" : "");
  };
  tick();
  const timer = setInterval(tick, 1000);
  $("placeholder").hidden = true;
  try {
    const result = await api("/api/analyze", {
      workspace: activeWorkspace, samples, kali,
      prompt: boundedText("prompt"), evidence: boundedText("evidence"),
    });
    displayReport(result);
    setStatus(result.partial ? "部分完成" : "分析完成", result.partial ? "busy" : "ready");
  } catch (error) {
    showError(error.message);
    elapsed.textContent = currentReport ? "本次分析失败，仍显示上次报告。" : "本次分析未生成报告。";
    elapsed.classList.add("partial");
    $("placeholder").hidden = Boolean(currentReport);
    setStatus("分析失败", "error");
  } finally {
    clearInterval(timer);
    setBusy(false);
  }
});

function updateMeters() {
  for (const id of ["prompt", "evidence"]) {
    const bytes = new TextEncoder().encode($(id).value).length;
    const info = $(id + "-info");
    info.classList.toggle("clipped", bytes > promptLimit);
    info.textContent = bytes > promptLimit
      ? `仅取前 ${promptLimit} 字节` : `${bytes} / ${promptLimit} B`;
  }
}

$("prompt").addEventListener("input", updateMeters);
$("evidence").addEventListener("input", updateMeters);

$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(currentReport);
    setStatus("已复制报告");
  } catch {
    showError("浏览器无法访问剪贴板，请使用下载 Markdown。");
  }
});

function download(content, filename, type) {
  const url = URL.createObjectURL(new Blob([content + "\n"], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

$("save").addEventListener("click", () => {
  download(currentReport, "offline-analysis.md", "text/markdown;charset=utf-8");
});

$("save-evidence").addEventListener("click", () => {
  if (currentEvidence !== null) {
    download(JSON.stringify(currentEvidence, null, 2), "offline-analysis.evidence.json", "application/json");
  }
});

$("quit").addEventListener("click", async () => {
  setBusy(true);
  try {
    await api("/api/quit", {});
    closed = true;
    sessionStorage.removeItem("adt-session");
    setStatus("已退出，可以关闭此页", "closed");
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
  }
});

async function initialize() {
  try {
    const data = await api("/api/config");
    limit = data.maxSamples;
    promptLimit = data.maxPromptBytes;
    $("kali").checked = false;
    updateMeters();
    $("model").textContent = data.model;
    $("model").title = data.modelBaseUrl;
    closed = false;
    if (data.workspace) {
      $("workspace").value = data.workspace;
      await loadWorkspace();
    } else {
      setStatus("界面就绪");
      setBusy(false);
    }
  } catch (error) {
    showError(`本地界面无法连接。${error.message}`);
    setStatus("连接已关闭", "closed");
    setBusy(false);
  }
}

initialize();
