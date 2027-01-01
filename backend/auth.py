import os, uuid
from fastapi import Request, HTTPException, Depends
from authlib.integrations.starlette_client import OAuth
from itsdangerous import URLSafeTimedSerializer, BadSignature
from sqlalchemy.orm import Session
from database import get_db
from models import User

oauth = OAuth()
oauth.register(
    name="google",
    client_id=os.getenv("GOOGLE_CLIENT_ID", "dev"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "dev"),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)

serializer = URLSafeTimedSerializer(os.getenv("SECRET_KEY", "dev"), salt="graphon")

def make_token(uid):
    return serializer.dumps({"uid": uid})

def read_token(t):
    try:
        return serializer.loads(t, max_age=60 * 60 * 24 * 30)["uid"]
    except BadSignature:
        raise HTTPException(401, "bad token")

def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    t = request.cookies.get("graphon_token")
    if not t:
        a = request.headers.get("Authorization", "")
        t = a[7:] if a.startswith("Bearer ") else None
    if not t:
        raise HTTPException(401, "no token")
    u = db.query(User).filter(User.id == read_token(t)).first()
    if not u:
        raise HTTPException(401, "no user")
    return u

def upsert_google_user(db: Session, d: dict) -> User:
    u = db.query(User).filter(User.google_id == d.get("sub")).first() or \
        db.query(User).filter(User.email == d.get("email")).first()
    if not u:
        u = User(
            id=str(uuid.uuid4()),
            google_id=d.get("sub"),
            email=d.get("email"),
            display_name=d.get("name") or d.get("email").split("@")[0],
            avatar_url=d.get("picture"),
            is_admin=(d.get("email") == os.getenv("ADMIN_EMAIL")),
        )
        db.add(u)
    else:
        u.google_id = d.get("sub")
        u.display_name = u.display_name or d.get("name")
        u.avatar_url = u.avatar_url or d.get("picture")
    db.commit()
    db.refresh(u)
    return u
