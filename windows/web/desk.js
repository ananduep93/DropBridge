"use strict";
const pair = document.querySelector("#pair");
pair.addEventListener("focus", () => pair.select());
const qr = document.querySelector(".qr");
const recent = document.querySelector("#recent");
const statusText = document.querySelector("#deskStatus");
const expiry = document.querySelector("#expiry");
const newLink = document.querySelector("#newLink");
const current = document.querySelector("#current");
const currentName = document.querySelector("#currentName");
const currentBar = document.querySelector("#currentBar");
const total = document.querySelector("#total");
const size = n => n < 1024 ? n + " B" : n < 1024 ** 2 ? (n / 1024).toFixed(1) + " KB" : (n / 1024 ** 2).toFixed(1) + " MB";
let version = 0;
let timer;

newLink.addEventListener("click", async () => {
  newLink.disabled = true;
  try {
    const response = await fetch("/new-link", {method: "POST", headers: {"X-DropBridge-Desk": "1"}});
    if (!response.ok) throw new Error();
    statusText.textContent = "New link made. The old link no longer works.";
  } catch {
    statusText.textContent = "Couldn't make a new link. Is DropBridge still running?";
  } finally {
    newLink.disabled = false;
    clearTimeout(timer);
    refresh();
  }
});

async function refresh() {
  try {
    const response = await fetch("/status");
    if (!response.ok) throw new Error();
    const state = await response.json();
    if (pair.value !== state.url) pair.value = state.url;
    if (state.version !== version) {
      version = state.version;
      qr.src = "/pair.svg?v=" + version;
    }
    const minutes = Math.ceil(state.expires_in / 60);
    expiry.textContent = "This link stops working after " + minutes + " min without a transfer. A new one then appears here.";
    document.querySelector("#folder").textContent = state.folder;
    if (state.current) {
      current.hidden = false;
      currentName.textContent = "Receiving " + state.current.name + " · " + size(state.current.done) + " of " + size(state.current.total);
      currentBar.max = Math.max(1, state.current.total);
      currentBar.value = state.current.done;
    } else {
      current.hidden = true;
    }
    const rows = state.recent.map(file => {
      const row = document.createElement("li");
      row.textContent = file.name + " · " + size(file.bytes) + " · " + file.time +
        (file.blocked ? " · renamed so it can't run by accident" : "");
      return row;
    });
    if (!rows.length) {
      const row = document.createElement("li");
      row.textContent = "Nothing received yet.";
      rows.push(row);
    }
    recent.replaceChildren(...rows);
    total.textContent = state.limit
      ? size(state.received) + " of " + size(state.limit) + " used this session"
      : size(state.received) + " received this session";
    if (statusText.textContent.startsWith("Receiver stopped")) statusText.textContent = "";
  } catch {
    statusText.textContent = "Receiver stopped. Start DropBridge again to reconnect.";
  } finally {
    timer = setTimeout(refresh, 1000);
  }
}
refresh();
