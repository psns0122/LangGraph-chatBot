from typing import Optional, Dict, List, Any
from uuid import uuid4
from infrastructure.MemoryChatStore import MemoryChatStore
from application.graph.ChatGraph import ChatGraph

class ChatApplication:
    def __init__(self, store: Optional[MemoryChatStore] = None, graph: Optional[ChatGraph] = None) -> None:
        self.store = store or MemoryChatStore()
        self.graph = graph or ChatGraph()

    def chat(self, sessionId: Optional[str], message: str) -> dict:
        actualSessionId = sessionId or str(uuid4())

        self.store.appendMessage(actualSessionId, "user", message)

        historyModels = self.store.getHistory(actualSessionId)
        history: List[Dict[str, str]] = [{"role": m.role, "content": m.content} for m in historyModels]

        sessionVars: Dict[str, Any] = self.store.getSessionVars(actualSessionId)
        payrollSlots = sessionVars.get("payrollSlots", {}) or {}

        state = {
            "sessionId": actualSessionId,
            "userQuestion": message,
            "history": history,
            "errors": [],
            "sessionVars": sessionVars,
            "payrollSlots": payrollSlots,
        }

        resultState = self.graph.invoke(state)
        finalAnswer = resultState.get("finalAnswer", "(no answer)")

        patchVars: Dict[str, Any] = {}
        routeType = resultState.get("routeType")
        newSlots = resultState.get("payrollSlots")
        responseBlocks = resultState.get("responseBlocks")
        intentType = resultState.get("intentType")

        if isinstance(routeType, str) and routeType:
            patchVars["lastRouteType"] = routeType
            if routeType.startswith("PAYROLL"):
                patchVars["activeMode"] = "PAYROLL"

        if isinstance(newSlots, dict):
            patchVars["payrollSlots"] = newSlots
        if isinstance(responseBlocks, list):
            patchVars["lastResponseBlocks"] = responseBlocks
        if isinstance(intentType, str) and intentType:
            patchVars["lastIntentType"] = intentType

        if patchVars:
            self.store.mergeSessionVars(actualSessionId, patchVars)

        self.store.appendMessage(actualSessionId, "assistant", finalAnswer)

        return {
            "sessionId": actualSessionId,
            "answer": finalAnswer,
            "historySize": self.store.getHistorySize(actualSessionId),
        }
