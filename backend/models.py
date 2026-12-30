from datetime import datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean
from database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    google_id = Column(String, unique=True, nullable=True)
    email = Column(String, unique=True, nullable=False)
    display_name = Column(String, nullable=True)
    avatar_url = Column(String, nullable=True)
    username = Column(String, unique=True, nullable=True)
    username_changed_at = Column(DateTime, nullable=True)
    is_admin = Column(Boolean, default=False)
    agreed_terms_at = Column(DateTime, nullable=True)

class Chat(Base):
    __tablename__ = "chats"
    id = Column(String, primary_key=True)
    type = Column(String, default="direct")
    title = Column(String, nullable=True)

class ChatMember(Base):
    __tablename__ = "chat_members"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(String, index=True)
    user_id = Column(String, index=True)

class Message(Base):
    __tablename__ = "messages"
    id = Column(String, primary_key=True)
    chat_id = Column(String, index=True)
    sender_id = Column(String, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class Report(Base):
    __tablename__ = "reports"
    id = Column(String, primary_key=True)
    reporter_id = Column(String)
    target_id = Column(String)
    category = Column(String)
    text = Column(Text, nullable=True)
    status = Column(String, default="open")
    created_at = Column(DateTime, default=datetime.utcnow)
