from pydantic import BaseModel
from typing import Optional

class UsernameIn(BaseModel):
    username: str

class ReportIn(BaseModel):
    target_user_id: str
    category: str
    text: Optional[str] = None

class AcceptTermsIn(BaseModel):
    accepted: bool
