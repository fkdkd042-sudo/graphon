// После деплоя бэкенда на Render — поменяй apiBase и wsBase на его URL.
// Пока localhost: используется для локальной разработки.
window.__CONFIG__ = {
  apiBase: "http://localhost:8000",
  wsBase:  "ws://localhost:8000"
};
