// API идёт через тот же домен (netlify.app), проксируется правилами из netlify.toml.
// WebSocket — напрямую на Render (WebSocket не использует cookie).
window.__CONFIG__ = {
  apiBase: "",
  wsBase:  "wss://graphon-api.onrender.com"
};
