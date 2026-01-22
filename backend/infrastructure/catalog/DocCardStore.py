from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any, Optional

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma

from infrastructure.catalog.DocCatalog import DocCatalog, DocCard


class DocCardStore:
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
            persist_directory=str(self.persistDir),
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
