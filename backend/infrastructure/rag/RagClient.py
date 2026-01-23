from __future__ import annotations

import shutil
import time
import logging
import gc
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Optional, Tuple

from langchain_core.documents import Document
from langchain_community.document_loaders import DirectoryLoader, PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma

logger = logging.getLogger("RagClient")

@dataclass
class RagHit:
    content: str
    metadata: Dict
    score: Optional[float]


class RagClient:
    """
    Thin Slice 4:
    - data/docs/*.pdf 로부터 문서를 로드하고
    - storage/chroma 에 Chroma 인덱스를 만든 뒤
    - 질문으로 top-k 유사 청크를 반환한다.
    """

    def __init__(
        self,
        docsDir: Optional[str] = None,
        persistDir: Optional[str] = None,
        collectionName: str = "briquebot",
        chunkSize: int = 800,
        chunkOverlap: int = 120,
        embeddingModel: str = "sentence-transformers/all-MiniLM-L6-v2",
    ) -> None:
        projectRoot = Path(__file__).resolve().parents[2]
        self.docsDir = Path(docsDir) if docsDir else (projectRoot / "data" / "docs")
        self.persistDir = Path(persistDir) if persistDir else (projectRoot / "data" / "storage" / "chroma")
        self.collectionName = collectionName
        self.chunkSize = chunkSize
        self.chunkOverlap = chunkOverlap
        self.embeddingModel = embeddingModel

        self.embeddings = HuggingFaceEmbeddings(model_name=self.embeddingModel)
        self.vectorStore: Optional[Chroma] = None
        self.internalEnsureStore()

    def internalEnsureStore(self) -> None:
        self.persistDir.mkdir(parents=True, exist_ok=True)

        # 기존 인덱스 로드(없어도 OK)
        self.internalEnsureLayout()
        self.vectorStore = Chroma(
            collection_name=self.collectionName,
            persist_directory=str(self.internalGetActiveDir()),
            embedding_function=self.embeddings,
        )

        # 컬렉션이 비었으면 새로 빌드 시도
        try:
            existingCount = self.vectorStore._collection.count()  # type: ignore
        except Exception:
            existingCount = 0

        if existingCount == 0:
            self.internalBuildIndexIfPossible()

    def internalBuildIndexIfPossible(self) -> None:
        if not self.docsDir.exists():
            return

        pdfPaths = list(self.docsDir.glob("**/*.pdf"))
        if not pdfPaths:
            return

        loader = DirectoryLoader(
            str(self.docsDir),
            glob="**/*.pdf",
            loader_cls=PyPDFLoader,
            show_progress=True,
            use_multithreading=False,
        )
        docs: List[Document] = loader.load()

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunkSize,
            chunk_overlap=self.chunkOverlap,
            separators=["\n\n", "\n", " ", ""],
        )
        chunks = splitter.split_documents(docs)

        # add_documents는 같은 persistDir/collectionName에 누적됨
        assert self.vectorStore is not None
        self.vectorStore.add_documents(chunks)

    def retrieve(self, question: str, k: int = 5) -> Tuple[str, List[Dict]]:
        """
        return:
          - context(str): 상위 청크들을 합친 텍스트
          - sources(list): 파일/페이지/score 등 메타
        """
        assert self.vectorStore is not None

        # 문서가 하나도 없을 때
        try:
            if self.vectorStore._collection.count() == 0:  # type: ignore
                return "", []
        except Exception:
            pass

        results = self.vectorStore.similarity_search_with_score(question, k=k)

        hits: List[RagHit] = []
        for doc, score in results:
            hits.append(
                RagHit(
                    content=doc.page_content,
                    metadata=doc.metadata or {},
                    score=float(score) if score is not None else None,
                )
            )

        contextParts: List[str] = []
        sources: List[Dict] = []
        for i, h in enumerate(hits, start=1):
            contextParts.append(f"[{i}] {h.content}")
            sources.append(
                {
                    "rank": i,
                    "source": h.metadata.get("source"),
                    "page": h.metadata.get("page"),
                    "score": h.score,
                }
            )

        return "\n\n".join(contextParts), sources

    def retrieveWithDocFilter(
            self,
            question: str,
            selectedFileNames: List[str],
            queryList: List[str],
            k: int = 5
    ) -> Tuple[str, List[Dict]]:
        assert self.vectorStore is not None

        # 필터가 없으면 기존처럼
        if not selectedFileNames:
            return self.retrieve(question, k=k)

        # Chroma filter가 버전마다 다를 수 있어서 "후처리 필터"로 안전하게 간다.
        # 1) queryList로 넓게 뽑고
        # 2) source 끝이 selectedFileName인 것만 남김
        wideK = max(60, k * 10)
        mergedResults = []
        for q in queryList[:10]:
            mergedResults.extend(self.vectorStore.similarity_search_with_score(q, k=wideK))

        # dedupe + filter
        keep = []
        seen = set()
        for doc, score in mergedResults:
            meta = doc.metadata or {}
            src = str(meta.get("source") or "")
            fileName = Path(src).name if src else ""
            if fileName not in selectedFileNames:
                continue
            key = (fileName, meta.get("page"), doc.page_content[:80])
            if key in seen:
                continue
            seen.add(key)
            keep.append((doc, score))

        if not keep:
            return "", []

        keep = keep[:k]

        contextParts: List[str] = []
        sources: List[Dict] = []
        for i, (doc, score) in enumerate(keep, start=1):
            contextParts.append(f"[{i}] {doc.page_content}")
            meta = doc.metadata or {}
            src = str(meta.get("source") or "")
            sources.append(
                {
                    "rank": i,
                    "source": src,
                    "page": meta.get("page"),
                    "fileName": Path(src).name if src else None,
                    "score": float(score) if score is not None else None,
                }
            )

        return "\n\n".join(contextParts), sources

    # ===== Versioned persist dir helpers =====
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
        self.internalEnsureLayout()
        key = self.internalReadCurrentKey()
        if key:
            d = self.internalVersionsDir() / key
            if d.exists():
                return d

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
                logger.info(f"[RagClient] moved old -> {dst}")
                return
            except Exception as e:
                lastErr = e
                time.sleep(0.2 * (i + 1))

        # 끝까지 실패하면 경고만 남기고 포기
        logger.warning(f"[RagClient] move old failed (locked, keep as-is): {src}\n\terr={lastErr}")

    def rebuildIndexSwap(self) -> None:
        self.internalEnsureLayout()

        oldKey = self.internalReadCurrentKey()

        # 1) 기존 스토어 먼저 닫아서 파일락 최소화
        self.internalCloseStore()

        newKey = f"v_{int(time.time())}"
        newDir = self.internalVersionsDir() / newKey
        newDir.mkdir(parents=True, exist_ok=True)

        # 2) 새 버전으로 새 store 생성
        newStore = Chroma(
            collection_name=self.collectionName,
            persist_directory=str(newDir),
            embedding_function=self.embeddings,
        )
        self.vectorStore = newStore

        # 3) 새 버전에 인덱스 빌드
        self.internalBuildIndexIfPossible()

        # 4) 포인터 교체
        self.internalWriteCurrentKey(newKey)
        logger.info(f"[RagClient] rebuildIndexSwap done current={newKey}")

        # 5) oldKey를 _old로 이동(가능하면)
        if oldKey and oldKey != newKey:
            self.internalBestEffortMoveToOld(oldKey)

    def cleanupOld(self, keepLatest: int = 2, maxAgeDays: int = 2) -> None:
        now = time.time()
        cutoff = now - (maxAgeDays * 86400)

        # _old 오래된 것 삭제
        oldDir = self.internalOldDir()
        if oldDir.exists():
            for d in oldDir.iterdir():
                if not d.is_dir():
                    continue
                try:
                    if d.stat().st_mtime < cutoff:
                        shutil.rmtree(d, ignore_errors=True)
                except Exception:
                    pass

        # versions 최신 keepLatest만 유지 (current 포함)
        currentKey = self.internalReadCurrentKey()
        vDir = self.internalVersionsDir()
        if not vDir.exists():
            return

        allDirs = [p for p in vDir.iterdir() if p.is_dir()]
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
            try:
                if p.stat().st_mtime > cutoff:
                    continue
            except Exception:
                continue
            self.internalBestEffortMoveToOld(p.name)

    def internalCloseStore(self) -> None:
        """
        Windows에서 chroma.sqlite3 / data_level0.bin 잠금 완화:
        - Chroma 내부 client system stop 시도
        - 참조 제거 + GC
        """
        try:
            vs = getattr(self, "vectorStore", None)
            if vs is not None:
                client = getattr(vs, "_client", None)
                system = getattr(client, "_system", None)
                if system is not None:
                    try:
                        system.stop()
                    except Exception:
                        pass
        finally:
            self.vectorStore = None
            gc.collect()
            time.sleep(0.2)