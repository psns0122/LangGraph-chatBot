from typing import Literal, Optional, List
from pydantic import BaseModel, Field

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class ChatRequest(BaseModel):
    sessionId: Optional[str] = Field(default=None, description="Client session id (optional)")
    message: str = Field(min_length=1)

class ChatResponse(BaseModel):
    sessionId: str
    answer: str
    historySize: int
