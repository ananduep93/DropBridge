"use strict";
const pair = document.querySelector("#pair");
pair.addEventListener("focus", () => pair.select());
const recent = document.querySelector("#recent");
const statusText = document.querySelector("#deskStatus");
const size = n => n < 1024 ? n + " B" : n < 1024 ** 2 ? (n / 1024).toFixed(1) + " KB" : (n / 1024 ** 2).toFixed(1) + " MB";
async function refresh() {
  try {
    const response = await fetch("/status");
    if (!response.ok) throw new Error();
    const state = await response.json();
    if (pair.value !== state.url) pair.value = state.url;
    document.querySelector("#folder").textContent = state.folder;
    const rows = state.recent.map(file => {
      const row = document.createElement("li");
      row.textContent = file.name + " · " + size(file.bytes) + " · " + file.time;
      return row;
    });
    if (!rows.length) {
      const row = document.createElement("li");
      row.textContent = "Nothing received yet.";
      rows.push(row);
    }
    recent.replaceChildren(...rows);
    statusText.textContent = "";
  } catch {
    statusText.textContent = "Receiver stopped. Start DropBridge again to reconnect.";
  } finally {
    setTimeout(refresh, 1500);
  }
}
refresh();
