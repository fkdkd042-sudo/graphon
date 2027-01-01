import os, uuid, time
from datetime import datetime, timedelta
from fastapi import FastAPI, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from database import Base, engine, get_db
from models import User, Chat, ChatMember, Message, Report
from schemas import UsernameIn, ReportIn, AcceptTermsIn
from auth import oauth, make_token, get_current_user, upsert_google_user, read_token
from support_bot import (get_support_chat, post_report, ensure_bot,
                        forward_to_admin_inbox, ensure_admin_in_inbox,
                        get_or_create_admin_inbox)

Base.metadata.create_all(bind=engine)
app = FastAPI()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(os.path.join(UPLOAD_DIR, "avatars"), exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

IS_PROD = os.getenv("FRONTEND_URL", "").startswith("https://")
print(f"[BOOT] IS_PROD={IS_PROD} FRONTEND_URL={os.getenv('FRONTEND_URL')}")

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "dev"),
    same_site="none" if IS_PROD else "lax",
    https_only=IS_PROD,
)

origins = [
    os.getenv("FRONTEND_URL", "http://localhost:5500"),
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]
print(f"[BOOT] CORS origins={origins}")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

COOLDOWN = timedelta(days=7)
conns = {}

@app.get("/api/debug/cookies")
def debug_cookies(request: Request):
    return {
        "cookies_present": list(request.cookies.keys()),
        "has_graphon_token": "graphon_token" in request.cookies,
        "origin": request.headers.get("origin"),
        "referer": request.headers.get("referer"),
        "IS_PROD": IS_PROD,
    }

@app.get("/api/debug/me")
def debug_me(request: Request, db: Session = Depends(get_db)):
    t = request.cookies.get("graphon_token")
    if not t:
        return {"error": "no cookie", "cookies": list(request.cookies.keys())}
    try:
        uid = read_token(t)
    except Exception as e:
        return {"error": "bad token", "detail": str(e), "token_prefix": t[:30]}
    user = db.query(User).filter(User.id == uid).first()
    if not user:
        return {"error": "user not found", "uid": uid}
    return {"user": {"id": user.id, "email": user.email, "username": user.username}}

@app.get("/auth/google")
async def auth_google(request: Request):
    uri = os.getenv("BACKEND_URL", "http://localhost:8000") + "/auth/google/callback"
    print(f"[AUTH] /auth/google redirect_uri={uri}")
    return await oauth.google.authorize_redirect(request, uri)

@app.get("/auth/google/callback")
async def callback(request: Request, db: Session = Depends(get_db)):
    print(f"[AUTH] callback start cookies={list(request.cookies.keys())}")
    try:
        token = await oauth.google.authorize_access_token(request)
        info = token.get("userinfo") or await oauth.google.parse_id_token(request, token)
    except Exception as e:
        print(f"[AUTH] ERROR authorize: {e}")
        raise HTTPException(400, f"OAuth failed: {e}")
    user = upsert_google_user(db, info)
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5500")
    resp = RedirectResponse(frontend_url + "/chats.html")
    is_prod = frontend_url.startswith("https://")
    resp.set_cookie(
        "graphon_token", make_token(user.id),
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        max_age=60 * 60 * 24 * 30,
        path="/",
    )
    print(f"[AUTH] OK user={user.email} is_prod={is_prod} -> {frontend_url}/chats.html")
    return resp

@app.get("/auth/dev")
def auth_dev(email: str = "test@local", db: Session = Depends(get_db)):
    if IS_PROD:
        raise HTTPException(404)
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(id=str(uuid.uuid4()), email=email, display_name=email.split("@")[0],
                 is_admin=(email == os.getenv("ADMIN_EMAIL")))
        db.add(u); db.commit(); db.refresh(u)
    return JSONResponse({"token": make_token(u.id), "user_id": u.id})

@app.get("/api/me")
def me(u: User = Depends(get_current_user)):
    return {"id": u.id, "email": u.email, "display_name": u.display_name,
            "avatar_url": u.avatar_url, "username": u.username,
            "username_changed_at": u.username_changed_at, "is_admin": u.is_admin,
            "agreed_terms": u.agreed_terms_at is not None}

@app.post("/api/me/display-name")
def update_display_name(d: dict, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    name = (d.get("display_name") or "").strip()
    if not name or len(name) > 64:
        raise HTTPException(400, "Имя: 1–64 символа")
    u.display_name = name
    db.commit()
    return {"display_name": u.display_name}

@app.post("/api/me/avatar")
async def upload_avatar(file: UploadFile = File(...), db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        raise HTTPException(400, "Только JPG/PNG/GIF/WEBP")
    content = await file.read()
    if len(content) > 3 * 1024 * 1024:
        raise HTTPException(400, "Максимум 3 МБ")
    fname = f"{u.id}_{int(time.time())}{ext}"
    path = os.path.join(UPLOAD_DIR, "avatars", fname)
    with open(path, "wb") as fp:
        fp.write(content)
    base = os.getenv("BACKEND_URL", "http://localhost:8000")
    u.avatar_url = f"{base}/uploads/avatars/{fname}"
    db.commit()
    return {"avatar_url": u.avatar_url}

@app.post("/api/me/accept-terms")
def accept(d: AcceptTermsIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if not d.accepted: raise HTTPException(400, "нужно принять")
    u.agreed_terms_at = datetime.utcnow(); db.commit(); return {"ok": True}

@app.post("/api/me/username")
def set_username(d: UsernameIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    n = d.username.strip().lower()
    if not (5 <= len(n) <= 32) or not all(c.isalnum() or c == "_" for c in n):
        raise HTTPException(400, "5-32, латиница/цифры/_")
    if db.query(User).filter(User.username == n, User.id != u.id).first():
        raise HTTPException(409, "занято")
    if u.username and u.username_changed_at:
        el = datetime.utcnow() - u.username_changed_at
        if el < COOLDOWN:
            l = COOLDOWN - el
            raise HTTPException(429, f"через {l.days} дн.")
    u.username = n; u.username_changed_at = datetime.utcnow(); db.commit()
    return {"username": n}

def _chat_to_dict(db, c, me_id):
    other_ids = [m.user_id for m in db.query(ChatMember).filter(ChatMember.chat_id == c.id).all() if m.user_id != me_id]
    other = db.query(User).filter(User.id.in_(other_ids)).first() if other_ids else None
    last = db.query(Message).filter(Message.chat_id == c.id).order_by(Message.created_at.desc()).first()
    return {"chat_id": c.id, "type": c.type,
            "title": c.title or (other.display_name if other else "Чат"),
            "other": {"id": other.id, "display_name": other.display_name,
                      "username": other.username, "avatar_url": other.avatar_url} if other else None,
            "last_message": last.text if last else ""}

@app.get("/api/chats")
def chats(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    ensure_bot(db); get_support_chat(db, u.id)
    if u.is_admin:
        ensure_admin_in_inbox(db, u.id)
    mids = [m.chat_id for m in db.query(ChatMember).filter(ChatMember.user_id == u.id).all()]
    out = [_chat_to_dict(db, c, u.id) for c in db.query(Chat).filter(Chat.id.in_(mids)).all()]
    out.sort(key=lambda x: (x["type"] != "admin_inbox", x["type"] != "support"))
    return out

@app.get("/api/users/search")
def search_users(q: str = Query(..., min_length=1), db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    q = q.strip().lower().lstrip("@")
    if not q: return []
    users = db.query(User).filter(User.username != None, User.id != u.id, User.username.like(f"%{q}%")).limit(20).all()
    return [{"id": x.id, "username": x.username, "display_name": x.display_name, "avatar_url": x.avatar_url} for x in users]

@app.post("/api/chats/direct")
def open_direct_chat(d: dict, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    target_id = d.get("user_id")
    if not target_id or target_id == u.id:
        raise HTTPException(400, "неверный user_id")
    target = db.query(User).filter(User.id == target_id).first()
    if not target:
        raise HTTPException(404, "пользователь не найден")
    my_mids = {m.chat_id for m in db.query(ChatMember).filter(ChatMember.user_id == u.id).all()}
    for c in db.query(Chat).filter(Chat.type == "direct").all():
        if c.id not in my_mids: continue
        members = {m.user_id for m in db.query(ChatMember).filter(ChatMember.chat_id == c.id).all()}
        if members == {u.id, target_id}:
            return _chat_to_dict(db, c, u.id)
    c = Chat(id=str(uuid.uuid4()), type="direct", title=None)
    db.add(c)
    db.add(ChatMember(chat_id=c.id, user_id=u.id))
    db.add(ChatMember(chat_id=c.id, user_id=target_id))
    db.commit(); db.refresh(c)
    return _chat_to_dict(db, c, u.id)

@app.get("/api/chats/{cid}/messages")
def msgs(cid: str, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if not db.query(ChatMember).filter(ChatMember.chat_id == cid, ChatMember.user_id == u.id).first():
        raise HTTPException(403, "не участник")
    ms = db.query(Message).filter(Message.chat_id == cid).order_by(Message.created_at).all()
    sids = list({m.sender_id for m in ms})
    umap = {x.id: x for x in db.query(User).filter(User.id.in_(sids)).all()}
    out = []
    for m in ms:
        s = umap.get(m.sender_id)
        out.append({"id": m.id, "sender_id": m.sender_id, "text": m.text,
                    "sender_name": (s.display_name if s else "user") or "user",
                    "sender_avatar": s.avatar_url if s else None,
                    "created_at": m.created_at.isoformat()})
    return out

@app.post("/api/chats/{cid}/messages")
async def post_message(cid: str, d: dict, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if not db.query(ChatMember).filter(ChatMember.chat_id == cid, ChatMember.user_id == u.id).first():
        raise HTTPException(403, "не участник")
    text = (d.get("text") or "").strip()
    if not text: raise HTTPException(400, "пусто")
    chat = db.query(Chat).filter(Chat.id == cid).first()
    m = Message(id=str(uuid.uuid4()), chat_id=cid, sender_id=u.id, text=text)
    db.add(m); db.commit(); db.refresh(m)
    payload = {"id": m.id, "sender_id": u.id, "text": text,
               "sender_name": u.display_name or u.username or "user",
               "sender_avatar": u.avatar_url,
               "created_at": m.created_at.isoformat()}
    for c in list(conns.get(cid, [])):
        try: await c.send_json(payload)
        except Exception: pass
    if chat and chat.type == "support" and not u.is_admin:
        fwd = forward_to_admin_inbox(db, u, text)
        if fwd:
            p2 = {"id": fwd.id, "sender_id": fwd.sender_id, "text": fwd.text,
                  "sender_name": u.display_name or u.username or "user",
                  "sender_avatar": u.avatar_url,
                  "created_at": fwd.created_at.isoformat()}
            for c in list(conns.get(fwd.chat_id, [])):
                try: await c.send_json(p2)
                except Exception: pass
    return payload

@app.post("/api/reports")
def report(d: ReportIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    t = db.query(User).filter(User.id == d.target_user_id).first()
    if not t: raise HTTPException(404, "нет пользователя")
    r = Report(id=str(uuid.uuid4()), reporter_id=u.id, target_id=t.id, category=d.category, text=d.text)
    db.add(r); db.commit(); db.refresh(r)
    post_report(db, r, u, t)
    return {"ok": True, "id": r.id}

@app.websocket("/ws/{cid}")
async def ws(ws: WebSocket, cid: str):
    await ws.accept()
    conns.setdefault(cid, []).append(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect: pass
    except Exception: pass
    finally:
        if ws in conns.get(cid, []):
            conns[cid].remove(ws)
