# GrapHon

Мессенджер с Google OAuth.

## Структура
- `backend/` — FastAPI (Python)
- `frontend/` — статика (HTML/JS)

## Деплой

1. **Render** → New → Blueprint → выбрать репо → Apply
2. **Netlify** → Add new site → Import from Git → Base directory: `frontend` → Deploy
3. В `frontend/config.js` поменять `apiBase` и `wsBase` на URL Render
4. В Render → Environment добавить `FRONTEND_URL` = URL Netlify
