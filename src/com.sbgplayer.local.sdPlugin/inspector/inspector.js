"use strict";

const $ = (id) => document.getElementById(id);
const defaultImage = "../assets/megafon.png";
const audioLimit = 8 * 1024 * 1024;
const imageLimit = 3 * 1024 * 1024;
const pageSize = 12;
const pending = new Map();

let language = "en";
let socket;
let context;
let action;
let counter = 0;
let ready = false;
let busy = false;
let assignment = null;
let page = null;
let currentStart = 0;
let nextStart = null;
let renderedQuery = "";
let deleteId = null;

function label(key) {
  return translations[language][key] || translations.en[key] || translations[language].invalidInput;
}

function status(key, isError = false) {
  $("status").textContent = key ? label(key) : "";
  $("status").classList.toggle("error", isError);
}

function translate() {
  document.documentElement.lang = language;
  document.querySelectorAll("[data-text]").forEach((element) => { element.textContent = label(element.dataset.text); });
  document.querySelectorAll("[data-placeholder]").forEach((element) => { element.placeholder = label(element.dataset.placeholder); });
}

function syncControls() {
  const disabled = !ready || busy;
  for (const id of ["volume", "mode", "stop", "browse", "search-button"]) $(id).disabled = disabled;
  $("clear").disabled = disabled || !assignment;
  $("lookup").disabled = disabled || !$("source").value.trim();
  $("preview-file").disabled = $("import").disabled = disabled || !$("audio").files.length;
  $("remote-assign").disabled = disabled || !page?.clipId;
  $("previous").disabled = disabled || currentStart === 0;
  $("next").disabled = disabled || nextStart === null;
  document.querySelectorAll("#results button").forEach((button) => { button.disabled = disabled; });
}

function request(command, fields = {}) {
  if (socket?.readyState !== WebSocket.OPEN) return Promise.reject(new Error("disconnected"));
  const requestId = String(++counter);
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      pending.delete(requestId);
      reject(new Error("timeout"));
    }, 35000);
    pending.set(requestId, { resolve, reject, timeout });
    try {
      socket.send(JSON.stringify({
        event: "sendToPlugin", action, context, payload: { ...fields, command, requestId },
      }));
    } catch (error) {
      clearTimeout(timeout);
      pending.delete(requestId);
      reject(error);
    }
  });
}

async function run(operation, success) {
  if (busy) return;
  busy = true;
  status("waiting");
  syncControls();
  try {
    const notice = await operation();
    status(notice || success);
  } catch (error) {
    status(error.message, true);
  } finally {
    busy = false;
    syncControls();
  }
}

function showAssignment(result) {
  assignment = result.clip;
  $("assigned-image").src = assignment?.image || defaultImage;
  $("assigned-title").textContent = assignment ? assignment.title || "Sound" : label("empty");
  $("assigned-issue").hidden = !assignment?.issue;
  $("assigned-issue").textContent = assignment?.issue ? label(assignment.issue) : "";
  $("volume").value = result.settings.volume;
  $("volume-value").textContent = $("volume").value + "%";
  $("mode").value = result.settings.mode;
  syncControls();
}

function showRemote(result) {
  page = result;
  $("remote-card").hidden = !result;
  $("remote-title").textContent = result?.title || "";
  $("remote-image").src = result?.image || defaultImage;
  $("remote-assign").hidden = !result?.clipId;
}

function refreshInspector() {
  return run(async () => {
    showAssignment(await request("init"));
    await loadLibrary($("search").value.trim(), 0);
  });
}

function connectOpenActionSocket(port, uuid, registerEvent, infoJSON, actionJSON) {
  if (socket && socket.readyState <= WebSocket.OPEN) return;
  const info = JSON.parse(infoJSON);
  const instance = JSON.parse(actionJSON);
  language = /^de(?:[-_]|$)/i.test(info.application.language) ? "de" : "en";
  context = uuid;
  action = instance.action;
  translate();
  status("connecting");
  const saved = instance.payload?.settings || {};
  const initialClip = saved.clipId ? { id: saved.clipId, title: saved.title } : null;
  showAssignment({ settings: { volume: 70, mode: "overlap", ...saved }, clip: initialClip });
  $("import-section").open = !initialClip;
  socket = new WebSocket("ws://127.0.0.1:" + port);
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.event !== "sendToPropertyInspector" || message.context !== context) return;
    const payload = message.payload;
    if (payload.inspectorOpened) {
      refreshInspector();
      return;
    }
    if (payload.playbackError) {
      status(payload.playbackError, true);
      return;
    }
    const waiter = pending.get(payload.requestId);
    if (!waiter) return;
    clearTimeout(waiter.timeout);
    pending.delete(payload.requestId);
    if (payload.error) waiter.reject(new Error(payload.error));
    else waiter.resolve(payload.result);
  };
  socket.onclose = () => {
    for (const waiter of pending.values()) {
      clearTimeout(waiter.timeout);
      waiter.reject(new Error("disconnected"));
    }
    pending.clear();
    ready = false;
    syncControls();
    status("disconnected", true);
  };
  socket.onopen = () => {
    socket.send(JSON.stringify({ event: registerEvent, uuid }));
    // OpenDeck preloads inspectors for every key. Load the library only on selection.
    ready = true;
    status();
    syncControls();
  };
}

function options() {
  return { mode: $("mode").value, volume: Number($("volume").value) };
}

function button(key, handler) {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label(key);
  element.addEventListener("click", handler);
  return element;
}

function assign(id) {
  return run(async () => showAssignment(await request("assign", { clipId: id })), "assignedOk");
}

async function loadLibrary(query, start) {
  const results = await request("search", { query, start });
  const list = $("results");
  list.replaceChildren();
  renderedQuery = query;
  currentStart = start;
  nextStart = results.next;
  $("paging").hidden = start === 0 && nextStart === null;
  if (!results.clips.length) {
    const item = document.createElement("li");
    item.className = "hint";
    item.textContent = label("noMatches");
    list.append(item);
  }
  for (const clip of results.clips) {
    const item = document.createElement("li");
    item.className = "result";
    const image = document.createElement("img");
    image.className = "tile small";
    image.alt = "";
    image.src = clip.image || defaultImage;

    const title = document.createElement("span");
    title.className = "clip-title grow";
    title.textContent = clip.title;
    if (clip.source) title.title = clip.source;

    const buttons = document.createElement("div");
    buttons.className = "buttons";
    buttons.append(
      button("preview", () => run(async () => {
        await request("preview", { clipId: clip.id, volume: options().volume });
      })),
      button("use", () => assign(clip.id)),
      button("delete", () => {
        deleteId = clip.id;
        $("delete-title").textContent = clip.title;
        $("delete-dialog").showModal();
      }),
    );
    item.append(image, title, buttons);
    list.append(item);
  }
}

function fileData(file, limit) {
  if (!file?.size) return Promise.reject(new Error("invalidInput"));
  if (file.size > limit) return Promise.reject(new Error("fileTooLarge"));
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("error", () => reject(new Error("invalidInput")));
    reader.addEventListener("load", () => resolve(reader.result.split(",", 2)[1]));
    reader.readAsDataURL(file);
  });
}

$("volume").addEventListener("input", () => { $("volume-value").textContent = $("volume").value + "%"; });
for (const id of ["volume", "mode"]) {
  $(id).addEventListener("change", () => run(async () => showAssignment(await request("options", options()))));
}
$("clear").addEventListener("click", () => run(async () => showAssignment(await request("clear")), "removed"));
$("stop").addEventListener("click", () => run(async () => { await request("stopPreview"); }));
$("audio").addEventListener("change", syncControls);
$("source").addEventListener("input", () => {
  showRemote(null);
  syncControls();
});
$("browse").addEventListener("click", () => run(async () => {
  await request("browse", { language, source: $("source").value.trim() });
}, "opened"));
$("lookup").addEventListener("click", () => run(async () => {
  const source = $("source").value.trim();
  const result = await request("lookup", { source });
  if ($("source").value.trim() !== source) return;
  showRemote(result);
  return result.imageError ? "artworkUnavailable" : "pageLoaded";
}));
$("remote-assign").addEventListener("click", () => { if (page?.clipId) assign(page.clipId); });
$("preview-file").addEventListener("click", () => run(async () => {
  const audio = await fileData($("audio").files[0], audioLimit);
  await request("previewFile", { audio, volume: options().volume });
}));
$("import-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const file = $("audio").files[0];
    const cover = $("image").files[0];
    const source = $("source").value.trim();
    const title = $("title").value.trim() || page?.title || file?.name.replace(/\.[^.]+$/, "") || "";
    const pageImage = page?.image?.split(",", 2)[1];
    const audio = await fileData(file, audioLimit);
    const image = cover ? await fileData(cover, imageLimit) : pageImage;
    showAssignment(await request("import", { audio, image, title: title.slice(0, 120), source }));
    $("audio").value = "";
    $("image").value = "";
    await loadLibrary($("search").value.trim(), 0);
  }, "assignedOk");
});
$("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(() => loadLibrary($("search").value.trim(), 0));
});
$("previous").addEventListener("click", () => run(() => loadLibrary(renderedQuery, Math.max(0, currentStart - pageSize))));
$("next").addEventListener("click", () => run(() => loadLibrary(renderedQuery, nextStart)));
$("cancel-delete").addEventListener("click", () => $("delete-dialog").close());
$("confirm-delete").addEventListener("click", () => {
  $("delete-dialog").close();
  run(async () => {
    await request("delete", { clipId: deleteId });
    await loadLibrary(renderedQuery, 0);
  }, "deleted");
});
