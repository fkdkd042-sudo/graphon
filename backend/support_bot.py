import uuid
from sqlalchemy.orm import Session
from models import User, Chat, ChatMember, Message

BOT_ID = "00000000-0000-0000-0000-000000000001"
ADMIN_INBOX_TITLE = "Жалобы и обращения"

def ensure_bot(db):
    b = db.query(User).filter(User.id == BOT_ID).first()
    if not b:
        b = User(id=BOT_ID, email="support@graphon.local",
                 display_name="GrapHon Поддержка", username="graphon_support")
        db.add(b); db.commit()
    return b

def get_support_chat(db, user_id):
    ensure_bot(db)
    for c in db.query(Chat).filter(Chat.type == "support").all():
        ms = db.query(ChatMember).filter(ChatMember.chat_id == c.id).all()
        ids = [m.user_id for m in ms]
        if user_id in ids and BOT_ID in ids:
            return c
    c = Chat(id=str(uuid.uuid4()), type="support", title="GrapHon Поддержка")
    db.add(c)
    db.add(ChatMember(chat_id=c.id, user_id=user_id))
    db.add(ChatMember(chat_id=c.id, user_id=BOT_ID))
    db.commit(); return c

def get_or_create_admin_inbox(db):
    c = db.query(Chat).filter(Chat.type == "admin_inbox").first()
    if not c:
        c = Chat(id=str(uuid.uuid4()), type="admin_inbox", title=ADMIN_INBOX_TITLE)
        db.add(c); db.commit(); db.refresh(c)
    return c

def ensure_admin_in_inbox(db, admin_id):
    c = get_or_create_admin_inbox(db)
    m = db.query(ChatMember).filter(ChatMember.chat_id == c.id, ChatMember.user_id == admin_id).first()
    if not m:
        db.add(ChatMember(chat_id=c.id, user_id=admin_id))
        db.commit()

def forward_to_admin_inbox(db, sender, text):
    admin = db.query(User).filter(User.is_admin == True).first()
    if not admin: return None
    ensure_admin_in_inbox(db, admin.id)
    c = get_or_create_admin_inbox(db)
    m = Message(id=str(uuid.uuid4()), chat_id=c.id, sender_id=sender.id, text=text)
    db.add(m); db.commit(); db.refresh(m)
    return m

def post_report(db, r, reporter, target):
    admin = db.query(User).filter(User.is_admin == True).first()
    if not admin: return
    ensure_admin_in_inbox(db, admin.id)
    c = get_or_create_admin_inbox(db)
    bot = ensure_bot(db)
    body = f"ЖАЛОБА\nОт: @{reporter.username or '—'}\nНа: @{target.username or '—'}\nКатегория: {r.category}\nТекст: {r.text or '—'}"
    m = Message(id=str(uuid.uuid4()), chat_id=c.id, sender_id=bot.id, text=body)
    db.add(m); db.commit(); db.refresh(m)
    return m
