from typing import Optional, Dict, List
from uuid import uuid4
from backend.infrastructure.MemoryChatStore import MemoryChatStore
from backend.application.graph.ChatGraph import ChatGraph

class ChatApplication:
    def __init__(self, store: Optional[MemoryChatStore] = None, graph: Optional[ChatGraph] = None) -> None:
        self.store = store or MemoryChatStore()
        self.graph = graph or ChatGraph()

    def chat(self, sessionId: Optional[str], message: str) -> dict:
        actualSessionId = sessionId or str(uuid4())

        self.store.appendMessage(actualSessionId, "user", message)

        historyModels = self.store.getHistory(actualSessionId)
        history: List[Dict[str, str]] = [{"role": m.role, "content": m.content} for m in historyModels]

        state = {
            "sessionId": actualSessionId,
            "userQuestion": message,
            "history": history,
            "errors": [],
        }

        resultState = self.graph.invoke(state)
        finalAnswer = resultState.get("finalAnswer", "(no answer)")

        self.store.appendMessage(actualSessionId, "assistant", finalAnswer)

        return {
            "sessionId": actualSessionId,
            "answer": finalAnswer,
            "historySize": self.store.getHistorySize(actualSessionId),
        }
