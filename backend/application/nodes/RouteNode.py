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


def internalLooksLikePayroll(qLower: str) -> bool:
    return any(
        k in qLower
        for k in [
            "연봉",
            "월급",
            "급여",
            "세전",
            "세후",
            "실수령",
            "공제",
            "국민연금",
            "건보",
            "보험",
        ]
    )


def internalLooksLikeTrip(qLower: str) -> bool:
    return any(k in qLower for k in ["출장", "출장비", "일비", "숙박비", "교통비"])


def internalLooksLikeSmallTalk(qLower: str) -> bool:
    return any(
        k in qLower
        for k in [
            "안녕",
            "하이",
            "hello",
            "hi",
            "ㅎㅎ",
            "ㅋㅋ",
            "고마워",
            "고맙",
            "thanks",
            "반가워",
            "잘 지내",
            "뭐해",
            "잡담",
            "수다",
        ]
    )


def internalLooksLikePolicy(qLower: str) -> bool:
    return any(k in qLower for k in ["취업규칙", "보안", "교육", "복리후생", "규정", "매뉴얼"])


class RouteNode:
    """
    RouteNode (메타데이터 기반 + sticky routing)
    - routing_hints.routeType 카드로 기본 라우팅
    - 단, 급여 모드(activeMode)면 명확한 이탈이 아닌 한 PAYROLL 유지
    """

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        qLower = internalNormalizeText(q)
        sessionVars = state.get("sessionVars") or {}
        activeMode = str(sessionVars.get("activeMode", "")).strip()
        tripIntent = internalLooksLikeTrip(qLower)
        payrollIntent = internalLooksLikePayroll(qLower)
        policyIntent = internalLooksLikePolicy(qLower)
        smallTalkIntent = internalLooksLikeSmallTalk(qLower)

        # 1) Sticky: PAYROLL 모드면 명확한 이탈이 아닌 한 유지
        if activeMode == "PAYROLL":
            if (policyIntent or tripIntent) and not payrollIntent:
                pass
            else:
                lastRoute = str(sessionVars.get("lastRouteType") or "PAYROLL_ONLY")
                if not lastRoute.startswith("PAYROLL"):
                    lastRoute = "PAYROLL_ONLY"
                logger.info(f"[RouteNode] sticky PAYROLL -> {lastRoute}")
                return {"routeType": lastRoute}

        if smallTalkIntent and not (payrollIntent or policyIntent or tripIntent):
            return {"routeType": "CHAT_ONLY"}

        if tripIntent and not policyIntent:
            return {"routeType": "RAG_ONLY", "tripIntent": True}

        # 2) 아니면 기존 라우팅 카드 점수 기반
        routeCards = internalLoadRouteCards()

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

        if bestRoute == "RAG_ONLY" and payrollIntent:
            bestRoute = "PAYROLL_ONLY"

        logger.info(f"[RouteNode] routeType={bestRoute} score={bestScore}")
        if tripIntent:
            return {"routeType": bestRoute, "tripIntent": True}
        return {"routeType": bestRoute}
