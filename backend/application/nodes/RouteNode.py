from __future__ import annotations

import logging
import re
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


def internalGetLastAssistantText(history: List[Dict[str, str]]) -> str:
    for m in reversed(history or []):
        if (m.get("role") or "") == "assistant":
            return m.get("content", "") or ""
    return ""


def internalInferPrevPayrollRoute(history: List[Dict[str, str]]) -> Optional[str]:
    """
    스토어에 routeType을 별도로 저장하지 않는 Thin Slice 버전:
    마지막 assistant 답변에 포함된 '급여 계산' 문구로 이전 흐름을 추정한다.
    """
    last = internalGetLastAssistantText(history)
    if not last:
        return None

    if "급여(추정)" in last:
        # 출장비 합산을 했던 답변이면 PAYROLL_TRIP으로 간주
        if "출장비" in last or "세후+출장비" in last or "근거:" in last:
            return "PAYROLL_TRIP"
        return "PAYROLL_ONLY"

    # 이전 stub 문구(혹시 남아있다면)
    if "(payroll" in last.lower() or "payroll" in last.lower():
        if "trip" in last.lower():
            return "PAYROLL_TRIP"
        return "PAYROLL_ONLY"

    return None


def internalLooksLikeFollowUpForSalary(qLower: str) -> bool:
    """
    '나 연봉 3550만원이야', '내가 삼천이라고 했는데' 같이
    계산 흐름에서 후속으로 들어오는 "추가정보/정정" 문장을 감지.
    """
    if any(k in qLower for k in ["연봉", "월급", "급여", "세후", "실수령", "세전", "공제"]):
        return True

    # 숫자+단위 느낌 (만원/만/억/천/백/십/원)
    if re.search(r"\d", qLower) and re.search(r"(억|만|만원|천|백|십|원)", qLower):
        return True

    # "삼천", "오천", "삼천오백" 등 한글 숫자 + 단위(천/백/십/만/억) 느낌
    if re.search(r"[일이삼사오육칠팔구영]", qLower) and re.search(r"(천|백|십|만|억)", qLower):
        return True

    # 정정/추가정보 패턴
    if any(k in qLower for k in ["내가", "나는", "나 ", "아니", "그게", "말한건", "맞아", "삼천"]):
        return True

    return False


class RouteNode:
    """
    RouteNode (메타데이터 기반 + 대화 연속성 보강)
    - routing_hints.routeType 카드로 기본 라우팅
    - 단, 이전 턴이 급여 계산 흐름이면 후속 메시지는 같은 routeType 유지
    """

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        qLower = internalNormalizeText(q)
        history = state.get("history", []) or []

        # 1) 이전에 급여 계산 흐름이었고, 이번 메시지가 후속/정정이면 route 유지
        prevPayroll = internalInferPrevPayrollRoute(history)
        if prevPayroll and internalLooksLikeFollowUpForSalary(qLower):
            logger.info(f"[RouteNode] continue prev payroll 🌟 routeType={prevPayroll}")
            return {"routeType": prevPayroll}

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

        logger.info(f"[RouteNode] 🌟 routeType={bestRoute} score={bestScore}")
        return {"routeType": bestRoute}
