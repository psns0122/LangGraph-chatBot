from __future__ import annotations

import logging
from typing import Dict, List, Optional, Any

from application.graph.GraphState import GraphState
from infrastructure.catalog.DocCatalog import DocCatalog, DocCard

logger = logging.getLogger("RouteNode")

internalRouteCardsCache: Optional[List[DocCard]] = None


def internalNormalizeText(text: str) -> str:
    return (text or "").strip().lower()


def internalGetList(hints: Dict[str, Any], key: str) -> List[str]:
    v = hints.get(key)
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return []


def internalLoadRouteCards() -> List[DocCard]:
    """
    메타카드 중 routingHints에 routeType이 있는 카드만 '라우팅 카드'로 사용.
    => PAYROLL_TRIP 같은 기능도 '문서'가 아니라 '라우팅 카드'로 메타에 추가하면 됨.
    """
    global internalRouteCardsCache
    if internalRouteCardsCache is not None:
        return internalRouteCardsCache

    cards = DocCatalog().loadAll()
    routeCards = []
    for c in cards:
        if isinstance(c.routingHints, dict) and str(c.routingHints.get("routeType", "")).strip():
            routeCards.append(c)

    internalRouteCardsCache = routeCards
    logger.info(f"[RouteNode] loaded routeCards={len(routeCards)}")
    return routeCards


def internalScore(qLower: str, chooseWhen: List[str], avoidWhen: List[str]) -> int:
    score = 0
    for w in chooseWhen:
        if w and w.lower() in qLower:
            score += 2
    for w in avoidWhen:
        if w and w.lower() in qLower:
            score -= 2
    return score


class RouteNode:
    """
    RouteNode (메타데이터 기반)
    - data/meta의 카드 중 routing_hints.routeType 이 있는 카드들을 읽어 라우팅한다.
    - 코드에 키워드 박지 않음.
    """

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        qLower = internalNormalizeText(q)

        routeCards = internalLoadRouteCards()

        # routeCard가 없으면 기본은 RAG_ONLY (하드코딩 키워드 없이도 안전)
        bestRoute = "RAG_ONLY"
        bestScore = 0

        for card in routeCards:
            hints = card.routingHints or {}
            routeType = str(hints.get("routeType", "")).strip()
            chooseWhen = internalGetList(hints, "choose_when")
            avoidWhen = internalGetList(hints, "avoid_when")

            score = internalScore(qLower, chooseWhen, avoidWhen)
            if score > bestScore:
                bestScore = score
                bestRoute = routeType

        logger.info(f"[RouteNode] routeType={bestRoute} score={bestScore}")
        return {"routeType": bestRoute}
