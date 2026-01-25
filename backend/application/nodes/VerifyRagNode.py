from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

from application.graph.GraphState import GraphState
from infrastructure.catalog.DocCatalog import DocCatalog, DocCard

logger = logging.getLogger("VerifyRagNode")

internalCardIndexCache: Optional[Dict[str, DocCard]] = None


def internalNormalizeName(fileName: str) -> str:
    return Path(fileName).name.lower().strip()


def internalLoadCardIndex() -> Dict[str, DocCard]:
    """
    fileName(base name) -> DocCard
    """
    global internalCardIndexCache
    if internalCardIndexCache is not None:
        return internalCardIndexCache

    cards = DocCatalog().loadAll()
    idx: Dict[str, DocCard] = {}
    for c in cards:
        if c.fileName:
            idx[internalNormalizeName(c.fileName)] = c

    internalCardIndexCache = idx
    logger.info(f"[VerifyRagNode] loaded cards={len(idx)}")
    return idx


def internalCountKeywordHits(contextLower: str, keywords: List[str]) -> int:
    hits = 0
    for k in keywords:
        kk = (k or "").strip().lower()
        if kk and kk in contextLower:
            hits += 1
    return hits


def internalHasMoney(context: str, location: Optional[str] = None) -> bool:
    if not context:
        return False
    if location:
        pattern = rf"{location}[^\n]*?(\d[\d,]{2,})\s*원"
        return bool(re.search(pattern, context))
    return bool(re.search(r"\d[\d,]{2,}\s*원", context))


class VerifyRagNode:
    """
    VerifyRagNode (메타데이터 기반)
    - selectedDocs(fileName) 기준으로 해당 DocCard.keywordsStrong를 가져온다.
    - ragContext에 strong 키워드가 일정 개수 이상 포함돼야 통과.
    - 부족하면 shouldExpand=True로 루프.
    """

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        context = (state.get("ragContext") or "").strip()
        intentType = state.get("intentType", "UNKNOWN")
        payrollSlots = state.get("payrollSlots") or {}
        trip = payrollSlots.get("trip") if isinstance(payrollSlots.get("trip"), dict) else {}
        location = (trip or {}).get("location")

        expandRound = int(state.get("expandRound") or 0)
        maxRounds = int(state.get("maxExpandRounds") or 2)

        # 근거 자체가 없으면 확장
        if not context:
            if expandRound < maxRounds:
                return {"shouldExpand": True, "expandRound": expandRound + 1}
            return {"shouldExpand": False}

        if intentType == "TRIP_COST" and not internalHasMoney(context, location=location):
            if expandRound < maxRounds:
                return {"shouldExpand": True, "expandRound": expandRound + 1}
            return {"shouldExpand": False, "ragContext": "", "sources": []}

        selectedDocs: List[str] = state.get("selectedDocs") or []
        if not selectedDocs:
            # 선택 문서가 없으면 커버리지 기준을 적용할 수 없음 -> 통과 처리(현재 슬라이스)
            return {"shouldExpand": False}

        idx = internalLoadCardIndex()

        # 선택 문서들의 keywordsStrong 합치기
        strong: List[str] = []
        for fn in selectedDocs:
            card = idx.get(internalNormalizeName(fn))
            if card and card.keywordsStrong:
                strong.extend(card.keywordsStrong)

        # strong 키워드가 없으면 통과 (카드가 빈 경우)
        strong = [x for x in strong if str(x).strip()]
        if not strong:
            return {"shouldExpand": False}

        contextLower = context.lower()
        hitCount = internalCountKeywordHits(contextLower, strong)

        # strong가 많을수록 최소 히트 수를 조금 올림
        minHits = 1 if len(strong) < 6 else 2
        ok = hitCount >= minHits

        if not ok:
            if expandRound < maxRounds:
                return {"shouldExpand": True, "expandRound": expandRound + 1}
            # 확장 끝났는데도 커버리지 실패 -> 근거 없음 처리
            return {
                "shouldExpand": False,
                "ragContext": "",
                "sources": [],
            }

        return {"shouldExpand": False}
