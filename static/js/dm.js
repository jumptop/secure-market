// static/js/dm.js
(function () {
  const container = document.getElementById("dm-container");
  // room은 인라인 스크립트 대신 data 속성으로 전달받는다(CSP 준수).
  const room = container.dataset.room;

  const socket = io();
  const log = document.getElementById("dm-log");
  const form = document.getElementById("dm-form");
  const input = document.getElementById("dm-input");

  // UTC ISO 문자열을 한국시간(KST) HH:MM 으로. 저장은 UTC, 표시만 KST.
  function fmtTime(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleTimeString("ko-KR", {
        hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Seoul",
      });
    } catch (e) { return ""; }
  }

  function appendMessage(username, content, createdAt) {
    const li = document.createElement("li");
    const nameEl = document.createElement("strong");
    nameEl.textContent = username + ": ";
    const bodyEl = document.createElement("span");
    bodyEl.textContent = content;  // textContent = XSS 차단
    const timeEl = document.createElement("small");
    timeEl.className = "msg-time";
    timeEl.textContent = fmtTime(createdAt);
    li.appendChild(nameEl);
    li.appendChild(bodyEl);
    li.appendChild(timeEl);
    log.appendChild(li);
    log.scrollTop = log.scrollHeight;
  }

  // 연결 전에는 입력을 잠근다. 연결 전 전송은 유실되므로.
  input.disabled = true;
  const ph = input.placeholder;
  input.placeholder = "연결 중...";

  socket.on("connect", function () {
    socket.emit("join_dm", { room: room });
    input.disabled = false;
    input.placeholder = ph;
  });

  socket.on("disconnect", function () {
    input.disabled = true;
    input.placeholder = "연결이 끊겼습니다";
  });

  socket.on("new_dm", function (msg) {
    appendMessage(msg.username, msg.content, msg.created_at);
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
