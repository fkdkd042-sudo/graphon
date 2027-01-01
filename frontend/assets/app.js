import { render } from "/assets/avatar.js";
const C = window.__CONFIG__ || {};
const API = C.apiBase ?? "http://localhost:8000";
const WS_BASE = C.wsBase ?? "ws://localhost:8000";
let me, current, ws, adminInboxWs, adminInboxChat;
const seenIds = new Set();

async function api(p, o={}){
  const r = await fetch(API+p, {credentials:"include",
    headers:{"Content-Type":"application/json"}, ...o});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

async function init(){
  try { me = await api("/api/me"); }
  catch { location.href = "/index.html"; return; }
  if (!me.agreed_terms || !me.username){ location.href = "/settings.html"; return; }
  document.getElementById("me-u").textContent = "@" + me.username;
  renderMeAvatar();
  const chats = await api("/api/chats");
  if (me.is_admin) adminInboxChat = chats.find(c => c.type === "admin_inbox");
  renderChatList(chats);
  if (me.is_admin && adminInboxChat) startAdminInboxWs();
}

function renderMeAvatar(){
  const box = document.getElementById("me-avatar");
  box.innerHTML = "";
  box.appendChild(render({userId: me.id, avatarUrl: me.avatar_url,
    displayName: me.display_name, username: me.username, size: 40}));
}

function renderChatList(chats){
  const list = document.getElementById("list"); list.innerHTML = "";
  for (const c of chats){
    const li = document.createElement("li");
    li.className = "chat-item";
    li.dataset.chatId = c.chat_id;
    li.appendChild(render({userId: c.other?.id || c.chat_id, avatarUrl: c.other?.avatar_url,
      displayName: c.other?.display_name || c.title, username: c.other?.username}));
    const m = document.createElement("div"); m.className = "meta";
    m.innerHTML = `<div class="name">${esc(c.title)}</div>
      <div class="preview">${esc(c.last_message||"")}</div>`;
    li.appendChild(m);
    li.onclick = () => openChat(c);
    list.appendChild(li);
  }
  filterChats();
}

function filterChats(){
  const q = document.getElementById("search").value.trim().toLowerCase();
  for (const li of document.getElementById("list").children) {
    const nameEl = li.querySelector(".name");
    const name = nameEl ? nameEl.textContent.toLowerCase() : "";
    li.style.display = name.includes(q) ? "" : "none";
  }
}
document.getElementById("search").addEventListener("input", filterChats);

function startAdminInboxWs(){
  if (!adminInboxChat) return;
  adminInboxWs = new WebSocket(`${WS_BASE}/ws/${adminInboxChat.chat_id}`);
  adminInboxWs.onmessage = e => {
    try {
      const m = JSON.parse(e.data);
      if (current && current.chat_id === adminInboxChat.chat_id) {
        addMsg(m, document.getElementById("msgs"));
      } else {
        const li = document.querySelector(`[data-chat-id="${adminInboxChat.chat_id}"]`);
        if (li) {
          const prev = li.querySelector(".preview");
          if (prev) prev.textContent = "● " + m.text;
        }
        document.title = "★ Новое сообщение — GrapHon";
      }
    } catch (err) { console.error("admin-inbox ws parse", err); }
  };
}

async function openChat(c){
  current = c;
  document.getElementById("list").style.display = "none";
  document.querySelector(".search").style.display = "none";
  document.getElementById("view").style.display = "block";
  document.getElementById("title").textContent = c.title;
  document.title = "GrapHon — " + c.title;
  if (ws) { try { ws.close(); } catch {} ws = null; }
  const box = document.getElementById("msgs"); box.innerHTML = ""; seenIds.clear();
  const msgs = await api(`/api/chats/${c.chat_id}/messages`);
  if (current !== c) return;
  box.innerHTML = ""; seenIds.clear();
  msgs.forEach(m => addMsg(m, box));
  box.scrollTop = box.scrollHeight;
  if (adminInboxChat && c.chat_id === adminInboxChat.chat_id) { ws = null; return; }
  ws = new WebSocket(`${WS_BASE}/ws/${c.chat_id}`);
  ws.onmessage = e => {
    try { const m = JSON.parse(e.data); addMsg(m, box); }
    catch (err) { console.error("ws parse", err); }
  };
}

function addMsg(m, box){
  if (seenIds.has(m.id)) return;
  seenIds.add(m.id);
  box.appendChild(msgEl(m));
  box.scrollTop = box.scrollHeight;
}

function msgEl(m){
  const wrap = document.createElement("div");
  const mine = m.sender_id === me.id;
  wrap.className = "msg-row " + (mine ? "me" : "other");
  if (!mine) {
    wrap.appendChild(render({userId: m.sender_id, avatarUrl: m.sender_avatar,
      displayName: m.sender_name, username: "", size: 32}));
  }
  const d = document.createElement("div");
  d.className = "msg";
  d.textContent = m.text;
  wrap.appendChild(d);
  return wrap;
}

function esc(s){return (s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}

document.getElementById("back").onclick = () => {
  document.getElementById("view").style.display = "none";
  document.getElementById("list").style.display = "block";
  document.querySelector(".search").style.display = "block";
  if (ws){ try { ws.close(); } catch {} ws = null; }
  current = null;
  document.title = "GrapHon — чаты";
  loadChats();
};

async function loadChats(){
  const chats = await api("/api/chats");
  if (me.is_admin) adminInboxChat = chats.find(c => c.type === "admin_inbox");
  renderChatList(chats);
}

document.getElementById("send").onclick = async () => {
  const i = document.getElementById("input");
  const text = i.value.trim();
  if (!text || !current) return;
  i.value = "";
  try {
    const r = await fetch(`${API}/api/chats/${current.chat_id}/messages`, {
      method: "POST", credentials: "include",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text})
    });
    if (r.ok){
      const m = await r.json();
      addMsg(m, document.getElementById("msgs"));
    }
  } catch (e) { console.error("send err:", e); }
};

document.getElementById("input").addEventListener("keydown", e => {
  if (e.key === "Enter") document.getElementById("send").click();
});

document.getElementById("btn-edit-profile").onclick = () => {
  const modal = document.getElementById("profile-modal");
  modal.classList.remove("hidden");
  document.getElementById("display-name-input").value = me.display_name || "";
  document.getElementById("avatar-file").value = "";
  document.getElementById("profile-msg").textContent = "";
  updateAvatarPreview();
};

function updateAvatarPreview() {
  const box = document.getElementById("avatar-preview");
  box.innerHTML = "";
  box.appendChild(render({userId: me.id, avatarUrl: me.avatar_url,
    displayName: me.display_name, username: me.username, size: 96}));
}

document.getElementById("btn-close-profile").onclick = () => {
  document.getElementById("profile-modal").classList.add("hidden");
};

document.getElementById("avatar-file").onchange = () => {
  const f = document.getElementById("avatar-file").files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = e => {
    const box = document.getElementById("avatar-preview");
    box.innerHTML = `<img src="${e.target.result}" style="width:96px;height:96px;border-radius:50%;object-fit:cover">`;
  };
  reader.readAsDataURL(f);
};

document.getElementById("btn-save-profile").onclick = async () => {
  const msg = document.getElementById("profile-msg");
  msg.textContent = "Сохранение...";
  msg.style.color = "#8b98a5";
  try {
    const name = document.getElementById("display-name-input").value.trim();
    if (name && name !== me.display_name) {
      const r = await fetch(`${API}/api/me/display-name`, {
        method: "POST", credentials: "include",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({display_name: name})
      });
      if (!r.ok) throw new Error(await r.text());
      me.display_name = (await r.json()).display_name;
    }
    const fileInput = document.getElementById("avatar-file");
    if (fileInput.files && fileInput.files[0]) {
      const fd = new FormData();
      fd.append("file", fileInput.files[0]);
      const r = await fetch(`${API}/api/me/avatar`, {
        method: "POST", credentials: "include", body: fd
      });
      if (!r.ok) throw new Error(await r.text());
      me.avatar_url = (await r.json()).avatar_url;
    }
    msg.textContent = "Сохранено";
    msg.style.color = "#4ade80";
    updateAvatarPreview();
    renderMeAvatar();
    setTimeout(async () => {
      document.getElementById("profile-modal").classList.add("hidden");
      await loadChats();
    }, 900);
  } catch (e) {
    msg.textContent = "Ошибка: " + e.message;
    msg.style.color = "#f87171";
  }
};

document.getElementById("btn-search-user").onclick = () => {
  const modal = document.getElementById("user-search-modal");
  modal.classList.remove("hidden");
  document.getElementById("user-search-input").value = "";
  document.getElementById("user-search-results").innerHTML = "";
  document.getElementById("user-search-input").focus();
};
document.getElementById("btn-close-user-search").onclick = () => {
  document.getElementById("user-search-modal").classList.add("hidden");
};

let searchSeq = 0;
async function doUserSearch() {
  const seq = ++searchSeq;
  const q = document.getElementById("user-search-input").value.trim();
  const box = document.getElementById("user-search-results");
  box.innerHTML = "";
  if (!q) return;
  try {
    const users = await api(`/api/users/search?q=${encodeURIComponent(q)}`);
    if (seq !== searchSeq) return;
    box.innerHTML = "";
    if (!users.length) {
      box.innerHTML = `<div style="color:#8b98a5;text-align:center;padding:12px">Никого не нашли</div>`;
      return;
    }
    for (const u of users) {
      const row = document.createElement("div");
      row.style.cssText = "display:flex;align-items:center;gap:10px;padding:8px;border-radius:8px;cursor:pointer";
      row.onmouseenter = () => row.style.background = "#24303c";
      row.onmouseleave = () => row.style.background = "";
      row.appendChild(render({userId: u.id, avatarUrl: u.avatar_url,
        displayName: u.display_name, username: u.username, size: 40}));
      const t = document.createElement("div");
      t.innerHTML = `<div style="font-weight:600">${esc(u.display_name || u.username)}</div>
        <div style="color:#8b98a5;font-size:12px">@${esc(u.username)}</div>`;
      row.appendChild(t);
      row.onclick = async () => {
        try {
          const chat = await api("/api/chats/direct", {
            method: "POST", body: JSON.stringify({user_id: u.id})
          });
          document.getElementById("user-search-modal").classList.add("hidden");
          await loadChats();
          openChat(chat);
        } catch (e) { alert("Ошибка: " + e.message); }
      };
      box.appendChild(row);
    }
  } catch (e) {
    if (seq !== searchSeq) return;
    box.innerHTML = `<div style="color:#f87171">Ошибка: ${esc(e.message)}</div>`;
  }
}

document.getElementById("btn-user-search").onclick = doUserSearch;
document.getElementById("user-search-input").addEventListener("keydown", e => {
  if (e.key === "Enter") doUserSearch();
});

init();
