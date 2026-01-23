from __future__ import annotations

from typing import Optional

from infrastructure.catalog.DocCardStore import DocCardStore
from infrastructure.rag.RagClient import RagClient


class AppContainer:
    """
    앱 전체에서 공유하는 인프라 인스턴스 컨테이너.
    - DocCardStore / RagClient 등을 프로세스당 1회만 생성해서 재사용한다.
    - Thin Slice 단계에서 "중복 인스턴스"로 인한 인덱스 불일치 문제를 막는 목적.
    """

    def __init__(self) -> None:
        self.internalCardStore: Optional[DocCardStore] = None
        self.internalRagClient: Optional[RagClient] = None

    def getCardStore(self) -> DocCardStore:
        if self.internalCardStore is None:
            self.internalCardStore = DocCardStore()
        return self.internalCardStore

    def getRagClient(self) -> RagClient:
        if self.internalRagClient is None:
            self.internalRagClient = RagClient()
        return self.internalRagClient


appContainer = AppContainer()
