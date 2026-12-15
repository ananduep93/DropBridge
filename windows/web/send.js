"use strict";
// Phone side of DropBridge. The pairing token arrives in the address after "#", which the
// browser never sends to the network. Keep it for this tab only and hide it from the address bar.
const MAX = 256 * 1024 * 1024;
const fromLink = location.hash.slice(1);
if (fromLink) {
  sessionStorage.setItem("dropbridge-token", fromLink);
  history.replaceState(null, "", location.pathname);
}
let token = sessionStorage.getItem("dropbridge-token") || "";

const files = document.querySelector("#files");
const send = document.querySelector("#send");
const message = document.querySelector("#message");
const progressBox = document.querySelector("#progressBox");
const progressText = document.querySelector("#progressText");
const progress = document.querySelector("#progress");
const sent = document.querySelector("#sent");
const size = n => n < 1024 ? n + " B" : n < 1024 ** 2 ? (n / 1024).toFixed(1) + " KB" : (n / 1024 ** 2).toFixed(1) + " MB";
let busy = false;

function say(text, kind) {
  message.textContent = text;
  message.dataset.kind = kind || "";
}

function ready() {
  send.disabled = busy || !token || !files.files.length;
}

if (!token) {
  document.querySelector("#noLink").hidden = false;
  files.disabled = true;
}
files.addEventListener("change", () => { say(""); ready(); });

// Sends one file as the request body. Resolves with the server's JSON and HTTP status.
function upload(file, onProgress) {
  return new Promise(resolve => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/upload");
    xhr.setRequestHeader("Authorization", "Bearer " + token);
    xhr.setRequestHeader("X-DropBridge-Client", "web-v1");
    xhr.setRequestHeader("X-File-Name", encodeURIComponent(file.name || "file"));
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.upload.onprogress = event => onProgress(event.loaded);
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
      resolve({status: xhr.status, data});
    };
    xhr.onerror = () => resolve({status: 0, data: {}});
    xhr.ontimeout = () => resolve({status: 0, data: {}});
    xhr.send(file);
  });
}

const wait = ms => new Promise(done => setTimeout(done, ms));

function addRow(text) {
  const row = document.createElement("li");
  row.textContent = text;
  sent.prepend(row);
}

send.addEventListener("click", async () => {
  const list = [...files.files];
  const tooBig = list.filter(file => file.size > MAX);
  if (tooBig.length) {
    say(tooBig.map(f => f.name).join(", ") + " is over 256 MB. Pick smaller files.", "error");
    return;
  }
  busy = true;
  files.disabled = true;
  ready();
  say("");
  progressBox.hidden = false;
  let done = 0;
  for (let i = 0; i < list.length; i++) {
    const file = list[i];
    const label = (list.length > 1 ? `File ${i + 1} of ${list.length}: ` : "") + file.name;
    let result;
    // The laptop takes one file at a time, so wait and retry while another phone is sending.
    for (let tries = 0; tries < 60; tries++) {
      progress.max = Math.max(1, file.size);
      progress.value = 0;
      progressText.textContent = label + " · starting";
      result = await upload(file, loaded => {
        progress.value = loaded;
        progressText.textContent = label + " · " + size(loaded) + " of " + size(file.size);
      });
      if (result.status !== 409) break;
      progressText.textContent = label + " · laptop is busy, waiting";
      await wait(2000);
    }
    if (result.status === 201) {
      done++;
      addRow("Sent " + result.data.name + " · " + size(result.data.bytes) +
        (result.data.blocked ? " · renamed so it can't run by accident" : ""));
      continue;
    }
    if (result.status === 0) {
      say("Lost the connection to the laptop. Check that the phone is on the same Wi-Fi and DropBridge is still open on the laptop, then try again.", "error");
    } else if (result.status === 401) {
      sessionStorage.removeItem("dropbridge-token");
      token = "";
      say("This link has expired. Scan the QR code on the laptop again.", "error");
    } else {
      say(result.data.error || "The laptop could not save " + file.name + ".", "error");
    }
    break;
  }
  if (done === list.length) {
    say(done === 1 ? "Sent. It's in the DropBridge Inbox on the laptop." : `All ${done} files sent. They're in the DropBridge Inbox on the laptop.`, "success");
    files.value = "";
  }
  progressBox.hidden = true;
  busy = false;
  files.disabled = !token;
  ready();
});
