from fastapi import APIRouter
from domain.ChatModels import ChatRequest, ChatResponse
from application.ChatApplication import ChatApplication

router = APIRouter()
chatApp = ChatApplication()

@router.get("/health")
def health() -> dict:
    return {"ok": True}

@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    result = chatApp.chat(req.sessionId, req.message)
    return ChatResponse(**result)
