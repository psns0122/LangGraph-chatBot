from typing import Dict, List, Any
from domain.ChatModels import ChatMessage

class MemoryChatStore:
    def __init__(self) -> None:
        self.sessions: Dict[str, List[ChatMessage]] = {}
        self.sessionVars: Dict[str, Dict[str, Any]] = {}

    def ensureSession(self, sessionId: str) -> None:
        if sessionId not in self.sessions:
            self.sessions[sessionId] = []
        if sessionId not in self.sessionVars:
            self.sessionVars[sessionId] = {}

    def getHistory(self, sessionId: str) -> List[ChatMessage]:
        self.ensureSession(sessionId)
        return list(self.sessions[sessionId])

    def appendMessage(self, sessionId: str, role: str, content: str) -> None:
        self.ensureSession(sessionId)
        self.sessions[sessionId].append(ChatMessage(role=role, content=content))

    def getHistorySize(self, sessionId: str) -> int:
        self.ensureSession(sessionId)
        return len(self.sessions[sessionId])

    def getSessionVars(self, sessionId: str) -> Dict[str, Any]:
        self.ensureSession(sessionId)
        return dict(self.sessionVars[sessionId])

    def mergeSessionVars(self, sessionId: str, patch: Dict[str, Any]) -> None:
        self.ensureSession(sessionId)
        cur = self.sessionVars[sessionId]
        for k, v in (patch or {}).items():
            if v is None:
                continue
            cur[k] = v
