from pathlib import Path

from fastapi import APIRouter

from domain.ChatModels import ChatRequest, ChatResponse
from application.ChatApplication import ChatApplication
from infrastructure.catalog.DocCatalog import DocCatalog
from infrastructure.AppContainer import appContainer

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

    files = []
    for c in cards:
        fn = (c.fileName or "").strip()
        if not fn:
            continue

        # 확장자 없는 건 제외
        if Path(fn).suffix == "":
            continue

        files.append({
            "name": fn,          # UI 표시용
            "docId": c.docId,    # 추후 필터/선택용
            "title": c.title,    # 설명/툴팁용
        })

    return {"files": files}

# 강제 새로고침
@router.post("/ingest/rebuild")
def rebuild() -> dict:
    cardStore = appContainer.getCardStore()
    ragClient = appContainer.getRagClient()

    cardStore.rebuildIndexSwap()
    ragClient.rebuildIndexSwap()
    return {"ok": True, "message": "rebuild completed"}

@router.post("/ingest/cleanup")
def cleanup() -> dict:
    cardStore = appContainer.getCardStore()
    ragClient = appContainer.getRagClient()

    cardStore.cleanupOld(keepLatest=2, maxAgeDays=2)
    ragClient.cleanupOld(keepLatest=2, maxAgeDays=2)
    return {"ok": True, "message": "cleanup completed"}
