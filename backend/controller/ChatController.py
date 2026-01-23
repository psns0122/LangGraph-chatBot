from fastapi import APIRouter
from domain.ChatModels import ChatRequest, ChatResponse
from application.ChatApplication import ChatApplication

from infrastructure.catalog.DocCatalog import DocCatalog
from application.nodes.CandidateSelectNode import cardStore
from application.nodes.RetrievePolicyNode import ragClient

router = APIRouter()
chatApp = ChatApplication()

# 연결 테스트
@router.get("/health")
def health() -> dict:
    return {"ok": True}

# 채팅
@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    result = chatApp.chat(req.sessionId, req.message)
    return ChatResponse(**result)

# 프론트 사이드바 목록
@router.get("/sources")
def sources() -> dict:
    cards = DocCatalog().loadAll()
    files = [{"name": c.fileName, "docId": c.docId, "title": c.title} for c in cards]
    return {"files": files}

# 강제 새로고침: DB 있든 없든 삭제 후 재생성
@router.post("/ingest/rebuild")
def rebuild() -> dict:
    cardStore.rebuildIndexSwap()
    ragClient.rebuildIndexSwap()
    return {"ok": True, "message": "rebuild completed"}

@router.post("/ingest/cleanup")
def cleanup() -> dict:
    cardStore.cleanupOld(keepLatest=2, maxAgeDays=2)
    ragClient.cleanupOld(keepLatest=2, maxAgeDays=2)
    return {"ok": True, "message": "cleanup completed"}