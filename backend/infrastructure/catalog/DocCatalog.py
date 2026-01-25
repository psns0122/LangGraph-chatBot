from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Any, Optional

logger = logging.getLogger("DocCatalog")


@dataclass
class DocCard:
    fileName: str
    docId: str
    title: str
    description: str
    expectedQ: List[str]
    keywordsStrong: List[str]
    keywordsWeak: List[str]
    keywordSynonyms: Dict[str, List[str]]
    routingHints: Dict[str, List[str]]

    def toCompactDict(self) -> Dict[str, Any]:
        return {
            "fileName": self.fileName,
            "docId": self.docId,
            "title": self.title,
            "description": self.description,
            "keywordsStrong": self.keywordsStrong,
            "routingHints": self.routingHints,
        }

    def toEmbeddingText(self) -> str:
        # 카드 임베딩용 텍스트(후보 선별 A단계)
        expected = "\n".join([f"- {q}" for q in self.expectedQ[:15]])
        strong = ", ".join(self.keywordsStrong[:30])
        weak = ", ".join(self.keywordsWeak[:20])
        syn = json.dumps(self.keywordSynonyms, ensure_ascii=False)[:800]
        hints = json.dumps(self.routingHints, ensure_ascii=False)[:400]
        return (
            f"[Title]\n{self.title}\n\n"
            f"[Description]\n{self.description}\n\n"
            f"[Expected Questions]\n{expected}\n\n"
            f"[KeywordsStrong]\n{strong}\n\n"
            f"[KeywordsWeak]\n{weak}\n\n"
            f"[Synonyms]\n{syn}\n\n"
            f"[RoutingHints]\n{hints}\n"
        )


class DocCatalog:
    def __init__(self, metaDir: Optional[str] = None) -> None:
        projectRoot = Path(__file__).resolve().parents[2]
        self.metaDir = Path(metaDir) if metaDir else (projectRoot / "data" / "meta")

    def loadAll(self) -> List[DocCard]:
        cards: List[DocCard] = []
        if not self.metaDir.exists():
            return cards

        # 1) json 우선
        for p in sorted(self.metaDir.glob("**/*.json")):
            cards.extend(self.internalLoadJson(p))

        # 2) txt는 "JSON처럼 생겼으면" json으로 파싱 시도
        for p in sorted(self.metaDir.glob("**/*.txt")):
            cards.extend(self.internalLoadTxtAsJson(p))

        # fileName 없는 카드 제거
        cards = [c for c in cards if c.fileName]
        return cards

    def internalLoadJson(self, path: Path) -> List[DocCard]:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"[DocCatalog] skip invalid json: {path} err={e}")
            return []
        if isinstance(raw, list):
            return [self.internalToCard(x) for x in raw]
        if isinstance(raw, dict):
            return [self.internalToCard(raw)]
        return []

    def internalLoadTxtAsJson(self, path: Path) -> List[DocCard]:
        text = path.read_text(encoding="utf-8").strip()
        # txt가 순수 json일 때만 처리(그 외 포맷이면 너가 나중에 정리해도 됨)
        try:
            raw = json.loads(text)
        except Exception:
            return []
        if isinstance(raw, list):
            return [self.internalToCard(x) for x in raw]
        if isinstance(raw, dict):
            return [self.internalToCard(raw)]
        return []

    def internalToCard(self, d: Dict[str, Any]) -> DocCard:
        return DocCard(
            fileName=str(d.get("fileName", "")).strip(),
            docId=str(d.get("docId", "")).strip(),
            title=str(d.get("title", "")).strip(),
            description=str(d.get("description", "")).strip(),
            expectedQ=list(d.get("expected_q", d.get("expectedQ", [])) or []),
            keywordsStrong=list(d.get("keywordsStrong", []) or []),
            keywordsWeak=list(d.get("keywordsWeak", []) or []),
            keywordSynonyms=dict(d.get("keywordSynonyms", {}) or {}),
            routingHints=dict(d.get("routing_hints", d.get("routingHints", {})) or {}),
        )
