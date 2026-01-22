from typing import Dict, List
from backend.domain.ChatModels import ChatMessage

class MemoryChatStore:
    def __init__(self) -> None:
        self.sessions: Dict[str, List[ChatMessage]] = {}

    def ensureSession(self, sessionId: str) -> None:
        if sessionId not in self.sessions:
            self.sessions[sessionId] = []

    def getHistory(self, sessionId: str) -> List[ChatMessage]:
        self.ensureSession(sessionId)
        return list(self.sessions[sessionId])

    def appendMessage(self, sessionId: str, role: str, content: str) -> None:
        self.ensureSession(sessionId)
        self.sessions[sessionId].append(ChatMessage(role=role, content=content))

    def getHistorySize(self, sessionId: str) -> int:
        self.ensureSession(sessionId)
        return len(self.sessions[sessionId])
