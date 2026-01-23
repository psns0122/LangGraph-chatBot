# from __future__ import annotations
#
# import gc
# import logging
# import time
# import shutil
# from pathlib import Path
# from typing import List, Dict, Any, Optional
#
# from langchain_core.documents import Document
# from langchain_huggingface import HuggingFaceEmbeddings
# from langchain_chroma import Chroma
#
# from infrastructure.catalog.DocCatalog import DocCatalog
#
# logger = logging.getLogger("DocCardStore")
#
# class DocCardStore:
#     def __init__(
#         self,
#         collectionName: str = "briquebot_doc_cards",
#         persistDir: Optional[str] = None,
#         embeddingModel: str = "sentence-transformers/all-MiniLM-L6-v2",
#     ) -> None:
#         projectRoot = Path(__file__).resolve().parents[2]
#         self.persistDir = Path(persistDir) if persistDir else (projectRoot / "data" / "storage" / "chroma_cards")
#         self.persistDir.mkdir(parents=True, exist_ok=True)
#
#         self.embeddings = HuggingFaceEmbeddings(model_name=embeddingModel)
#         self.store = Chroma(
#             collection_name=collectionName,
#             persist_directory=str(self.persistDir),
#             embedding_function=self.embeddings,
#         )
#
#     def ensureBuilt(self) -> None:
#         try:
#             count = self.store._collection.count()  # type: ignore
#         except Exception:
#             count = 0
#         if count > 0:
#             return
#
#         catalog = DocCatalog()
#         cards = catalog.loadAll()
#         if not cards:
#             return
#
#         docs: List[Document] = []
#         for c in cards:
#             docs.append(
#                 Document(
#                     page_content=c.toEmbeddingText(),
#                     metadata={
#                         "fileName": c.fileName,
#                         "docId": c.docId,
#                         "title": c.title,
#                     },
#                 )
#             )
#         self.store.add_documents(docs)
#
#     def searchCandidates(self, question: str, topN: int = 10) -> List[Dict[str, Any]]:
#         self.ensureBuilt()
#         results = self.store.similarity_search(question, k=topN)
#         out: List[Dict[str, Any]] = []
#         for d in results:
#             meta = d.metadata or {}
#             out.append(
#                 {
#                     "fileName": meta.get("fileName"),
#                     "docId": meta.get("docId"),
#                     "title": meta.get("title"),
#                     # 설명은 너무 길면 LLM에 부담이라 일부만
#                     "description": (d.page_content.split("[Description]\n")[-1][:280] if d.page_content else ""),
#                 }
#             )
#         # 중복 제거
#         uniq = {}
#         for x in out:
#             if x.get("fileName"):
#                 uniq[x["fileName"]] = x
#         return list(uniq.values())
#
#     def internalCloseStore(self) -> None:
#         """
#         Windows에서 chroma.sqlite3 잠금(WinError 32) 방지:
#         - Chroma 내부 client system stop
#         - 참조 제거 + GC
#         """
#         try:
#             if getattr(self, "store", None) is not None:
#                 client = getattr(self.store, "_client", None)
#                 system = getattr(client, "_system", None)
#                 if system is not None:
#                     try:
#                         system.stop()
#                     except Exception:
#                         pass
#         finally:
#             self.store = None  # type: ignore
#             gc.collect()
#             time.sleep(0.2)
#
#     def internalDeleteDirWithRetries(self, path: Path) -> None:
#         if not path.exists():
#             return
#         lastErr = None
#         for i in range(4):
#             try:
#                 shutil.rmtree(path)
#                 return
#             except Exception as e:
#                 lastErr = e
#                 time.sleep(0.2 * (i + 1))
#         raise lastErr  # type: ignore
#
#     def rebuildIndex(self) -> None:
#         """
#         새로고침용: 기존 chroma_cards를 삭제하고 카드 인덱스를 다시 만든다.
#         """
#         self.store = None  # type: ignore
#         self.internalCloseStore()
#         # 파일 잠금 방지용: store 교체
#         self.internalDeleteDirWithRetries(self.persistDir)
#
#         self.persistDir.mkdir(parents=True, exist_ok=True)
#         self.store = Chroma(
#             collection_name="briquebot_doc_cards",
#             persist_directory=str(self.persistDir),
#             embedding_function=self.embeddings,
#         )
#         self.ensureBuilt()
#         logger.info("[DocCardStore] rebuildIndex done")


import time
import shutil
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document
from infrastructure.catalog.DocCatalog import DocCatalog

logger = logging.getLogger("DocCardStore")

class DocCardStore:
    # 기존 __init__에서 self.persistDir를 "루트"로 유지한다고 가정:
    # self.persistDir = Path(persistDir) if persistDir else (projectRoot / "data" / "storage" / "chroma_cards")
    def __init__(
        self,
        collectionName: str = "briquebot_doc_cards",
        persistDir: Optional[str] = None,
        embeddingModel: str = "sentence-transformers/all-MiniLM-L6-v2",
    ) -> None:
        projectRoot = Path(__file__).resolve().parents[2]
        self.persistDir = Path(persistDir) if persistDir else (projectRoot / "data" / "storage" / "chroma_cards")
        self.persistDir.mkdir(parents=True, exist_ok=True)

        self.embeddings = HuggingFaceEmbeddings(model_name=embeddingModel)
        self.store = Chroma(
            collection_name=collectionName,
            persist_directory=str(self.internalGetActiveDir()),
            embedding_function=self.embeddings,
        )

    def ensureBuilt(self) -> None:
        try:
            count = self.store._collection.count()  # type: ignore
        except Exception:
            count = 0
        if count > 0:
            return

        catalog = DocCatalog()
        cards = catalog.loadAll()
        if not cards:
            return

        docs: List[Document] = []
        for c in cards:
            docs.append(
                Document(
                    page_content=c.toEmbeddingText(),
                    metadata={
                        "fileName": c.fileName,
                        "docId": c.docId,
                        "title": c.title,
                    },
                )
            )
        self.store.add_documents(docs)

    def searchCandidates(self, question: str, topN: int = 10) -> List[Dict[str, Any]]:
        self.ensureBuilt()
        results = self.store.similarity_search(question, k=topN)
        out: List[Dict[str, Any]] = []
        for d in results:
            meta = d.metadata or {}
            out.append(
                {
                    "fileName": meta.get("fileName"),
                    "docId": meta.get("docId"),
                    "title": meta.get("title"),
                    # 설명은 너무 길면 LLM에 부담이라 일부만
                    "description": (d.page_content.split("[Description]\n")[-1][:280] if d.page_content else ""),
                }
            )
        # 중복 제거
        uniq = {}
        for x in out:
            if x.get("fileName"):
                uniq[x["fileName"]] = x
        return list(uniq.values())

    def internalVersionsDir(self) -> Path:
        return self.persistDir / "versions"

    def internalOldDir(self) -> Path:
        return self.persistDir / "_old"

    def internalPointerPath(self) -> Path:
        return self.persistDir / "CURRENT"

    def internalEnsureLayout(self) -> None:
        self.internalVersionsDir().mkdir(parents=True, exist_ok=True)
        self.internalOldDir().mkdir(parents=True, exist_ok=True)

    def internalReadCurrentKey(self) -> Optional[str]:
        p = self.internalPointerPath()
        if not p.exists():
            return None
        key = p.read_text(encoding="utf-8").strip()
        return key or None

    def internalWriteCurrentKey(self, key: str) -> None:
        self.internalPointerPath().write_text(key, encoding="utf-8")

    def internalGetActiveDir(self) -> Path:
        """
        현재 사용 중인 chroma persist dir 반환 (versions/<key>)
        """
        self.internalEnsureLayout()
        key = self.internalReadCurrentKey()
        if key:
            d = self.internalVersionsDir() / key
            if d.exists():
                return d

        # 최초 1회: 기본 버전 생성
        key = f"v_{int(time.time())}"
        d = self.internalVersionsDir() / key
        d.mkdir(parents=True, exist_ok=True)
        self.internalWriteCurrentKey(key)
        return d

    def internalBestEffortMoveToOld(self, key: str) -> None:
        src = self.internalVersionsDir() / key
        if not src.exists():
            return

        dst = self.internalOldDir() / key
        if dst.exists():
            return

        # Windows 파일 잠금(WinError 32) 방어: 여러 번 재시도
        lastErr: Optional[Exception] = None
        for i in range(6):  # 총 6번 시도
            try:
                shutil.move(str(src), str(dst))
                logger.info(f"[DocCardStore] moved old -> {dst}")
                return
            except Exception as e:
                lastErr = e
                time.sleep(0.2 * (i + 1))

        # 끝까지 실패하면 경고만 남기고 포기 (rebuild 자체는 성공했으니 서버는 살려야 함)
        logger.warning(f"[DocCardStore] move old failed (locked, keep as-is): {src}\n\terr={lastErr}")

    def rebuildIndexSwap(self) -> None:
        """
        새로고침: 새 버전 디렉토리에 재생성 → CURRENT 포인터 교체 → 이전 버전은 _old로 이동(가능하면)
        """
        self.internalEnsureLayout()

        oldKey = self.internalReadCurrentKey()
        newKey = f"v_{int(time.time())}"
        newDir = self.internalVersionsDir() / newKey
        newDir.mkdir(parents=True, exist_ok=True)

        # 새 디렉토리에 새 store 생성
        newStore = Chroma(
            collection_name="briquebot_doc_cards",
            persist_directory=str(newDir),
            embedding_function=self.embeddings,
        )

        # store 스왑 후 빌드
        self.store = newStore
        self.ensureBuilt()

        # 포인터 교체
        self.internalWriteCurrentKey(newKey)

        logger.info(f"[DocCardStore] rebuild swap done current={newKey}")

    def cleanupOld(self, keepLatest: int = 2, maxAgeDays: int = 2) -> None:
        """
        _old 폴더에서 오래된 것 삭제 + versions에서 current 제외하고 너무 오래된/많은 것 정리
        """
        now = time.time()
        cutoff = now - (maxAgeDays * 86400)

        # 1) _old 오래된 것 삭제
        oldDir = self.internalOldDir()
        for d in oldDir.iterdir():
            if not d.is_dir():
                continue
            try:
                if d.stat().st_mtime < cutoff:
                    shutil.rmtree(d, ignore_errors=True)
            except Exception:
                pass

        # 2) versions에서 current + 최신 keepLatest만 남기고 나머지는 _old로 이동(가능하면)
        currentKey = self.internalReadCurrentKey()
        vDir = self.internalVersionsDir()
        allDirs: List[Path] = [p for p in vDir.iterdir() if p.is_dir()]

        allDirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)

        keepKeys = set()
        if currentKey:
            keepKeys.add(currentKey)
        for p in allDirs:
            if len(keepKeys) >= keepLatest:
                break
            keepKeys.add(p.name)

        for p in allDirs:
            if p.name in keepKeys:
                continue
            # 너무 최근이면 건드리지 않기
            try:
                if p.stat().st_mtime > cutoff:
                    continue
            except Exception:
                continue
            self.internalBestEffortMoveToOld(p.name)
