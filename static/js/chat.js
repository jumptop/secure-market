// static/js/chat.js
// CSP(script-src 'self') 때문에 인라인 스크립트를 못 쓴다. 외부 파일로 분리.
(function () {
  const socket = io();  // 같은 origin에 연결 (socket.io.min.js가 io를 제공)

  const log = document.getElementById("chat-log");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");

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
    // textContent가 핵심. innerHTML을 쓰면 content의 <script>가 실행된다.
    // textContent는 무엇이 들어오든 '텍스트'로만 그린다 = 저장형 XSS 차단.
    nameEl.textContent = username + ": ";

    const bodyEl = document.createElement("span");
    bodyEl.textContent = content;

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
    socket.emit("join_global");
    input.disabled = false;
    input.placeholder = ph;
  });

  socket.on("disconnect", function () {
    input.disabled = true;
    input.placeholder = "연결이 끊겼습니다";
  });

  socket.on("new_message", function (msg) {
    appendMessage(msg.username, msg.content, msg.created_at);
  });

  socket.on("rate_warning", function (data) {
    appendMessage("[시스템]", data.msg, "");
  });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    const content = input.value.trim();
    if (!content) return;
    // sender_id는 보내지 않는다. 서버가 세션에서 결정한다.
    socket.emit("send_message", { content: content });
    input.value = "";
  });
})();
