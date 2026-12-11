/* Live messaging for a single course thread. Falls back to the HTML form. */
(function () {
  const root = document.getElementById("chat-app");
  if (!root || typeof io === "undefined") return;

  const courseId = Number(root.dataset.courseId);
  const otherId = Number(root.dataset.otherId);
  const currentId = Number(root.dataset.currentId);
  const windowEl = document.getElementById("chat-window");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const status = document.getElementById("chat-status");

  const socket = io({ transports: ["websocket", "polling"] });

  socket.on("connect", function () {
    socket.emit("join_thread", { course_id: courseId, other_user_id: otherId });
    if (status) status.textContent = "Live";
  });

  socket.on("disconnect", function () {
    if (status) status.textContent = "Reconnecting…";
  });

  socket.on("new_message", function (message) {
    appendMessage(message);
    if (windowEl) windowEl.scrollTop = windowEl.scrollHeight;
  });

  function appendMessage(message) {
    if (!windowEl) return;
    const mine = Number(message.sender_id) === currentId;
    const row = document.createElement("div");
    row.className = "message-row" + (mine ? " mine" : "");

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.textContent = message.body;

    const meta = document.createElement("span");
    meta.className = "message-meta";
    meta.textContent = (mine ? "You" : message.sender_name) + " · " + message.created_at;
    bubble.appendChild(meta);

    row.appendChild(bubble);
    windowEl.appendChild(row);
  }

  if (form) {
    form.addEventListener("submit", function (event) {
      if (!socket.connected) return; // let the normal POST handle it
      event.preventDefault();
      const body = input.value.trim();
      if (!body) return;

      socket.emit("send_message", {
        course_id: courseId,
        other_user_id: otherId,
        body: body
      }, function (response) {
        if (response && response.ok) {
          input.value = "";
          input.focus();
        } else {
          alert((response && response.error) || "Message could not be sent.");
        }
      });
    });
  }
})();
