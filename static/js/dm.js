// static/js/dm.js
(function () {
  const container = document.getElementById("dm-container");
  // room은 인라인 스크립트 대신 data 속성으로 전달받는다(CSP 준수).
  const room = container.dataset.room;

  const socket = io();
  const log = document.getElementById("dm-log");
  const form = document.getElementById("dm-form");
  const input = document.getElementById("dm-input");

  function appendMessage(username, content) {
    const li = document.createElement("li");
    const nameEl = document.createElement("strong");
    nameEl.textContent = username + ": ";
    const bodyEl = document.createElement("span");
    bodyEl.textContent = content;  // textContent = XSS 차단
    li.appendChild(nameEl);
    li.appendChild(bodyEl);
    log.appendChild(li);
    log.scrollTop = log.scrollHeight;
  }

  socket.on("connect", function () {
    socket.emit("join_dm", { room: room });
  });

  socket.on("new_dm", function (msg) {
    appendMessage(msg.username, msg.content);
  });

  socket.on("rate_warning", function (data) {
    appendMessage("[시스템]", data.msg);
  });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    const content = input.value.trim();
    if (!content) return;
    socket.emit("send_dm", { room: room, content: content });
    input.value = "";
  });
})();
