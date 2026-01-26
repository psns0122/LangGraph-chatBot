from __future__ import annotations

import logging
import re
import os
from typing import Dict, List, Optional, Any

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

from application.graph.GraphState import GraphState
from application.nodes.intent_utils import (
    normalize_text,
    looks_like_chat,
    looks_like_payroll_intent,
    looks_like_policy_intent,
    looks_like_trip_detail,
    looks_like_trip_intent,
)
from infrastructure.catalog.DocCatalog import DocCatalog, DocCard

logger = logging.getLogger("RouteNode")

internalRouteCardsCache: Optional[List[DocCard]] = None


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


class RouteNode:
    """
    RouteNode (메타데이터 기반 + sticky routing)
    - routing_hints.routeType 카드로 기본 라우팅
    - 단, 급여 모드(activeMode)면 명확한 이탈이 아닌 한 PAYROLL 유지
    """

    def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
        apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
        if not apiKey:
            raise RuntimeError("GOOGLE_API_KEY is missing")
        self.client = genai.Client(api_key=apiKey)
        self.model = model

    def internalClassifyFallback(self, q: str) -> Optional[str]:
        if not q.strip():
            return None

        prompt = (
            "너는 사내 챗봇의 질문 분류기다.\n"
            "다음 중 하나만 출력해라: CHAT_ONLY, RAG_ONLY.\n"
            "CHAT_ONLY: 잡담/인사/감정 표현 등 업무 규정과 무관한 대화.\n"
            "RAG_ONLY: 사내 규정/정책/출장비 기준 등 문서 근거가 필요한 질문.\n\n"
            f"[질문]\n{q}\n"
        )

        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    max_output_tokens=30,
                ),
            )
            text = (resp.text or "").strip().upper()
            if "CHAT_ONLY" in text:
                return "CHAT_ONLY"
            if "RAG_ONLY" in text:
                return "RAG_ONLY"
            return None
        except genaiErrors.ClientError as e:
            logger.warning(f"[RouteNode] classify ClientError: {e}")
        except Exception as e:
            logger.exception(f"[RouteNode] classify unexpected: {e}")
        return None

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        history = state.get("history") or []
        qLower = normalize_text(q)
        sessionVars = state.get("sessionVars") or {}
        activeMode = str(sessionVars.get("activeMode", "")).strip()
        lastRouteType = str(sessionVars.get("lastRouteType") or "").strip()
        tripIntent = looks_like_trip_intent(qLower)
        payrollIntent = looks_like_payroll_intent(qLower)
        policyIntent = looks_like_policy_intent(qLower)
        tripDetails = looks_like_trip_detail(qLower)
        chatIntent = looks_like_chat(qLower)

        def internalIsNumericSalaryReply(question: str, historyItems: List[Dict[str, str]]) -> bool:
            if not question or not re.fullmatch(r"\D*(\d[\d,]*)\s*(천만원|만원|원)?\D*", question.strip()):
                return False
            for item in reversed(historyItems[-6:]):
                if str(item.get("role") or "") != "assistant":
                    continue
                content = str(item.get("content") or "")
                if "연봉" in content or "월급" in content or "급여" in content:
                    return True
            return False

        if internalIsNumericSalaryReply(q, history):
            payrollIntent = True

        # 1) Sticky: PAYROLL 모드면 급여/출장 의도가 있을 때만 유지
        if activeMode == "PAYROLL":
            if policyIntent:
                return {"routeType": "RAG_ONLY"}
            if chatIntent and not (payrollIntent or tripIntent or tripDetails):
                return {"routeType": "CHAT_ONLY"}
            if tripIntent and not payrollIntent and not tripDetails:
                return {"routeType": "RAG_ONLY"}
            if not (payrollIntent or tripIntent or tripDetails):
                classified = self.internalClassifyFallback(q)
                if classified:
                    return {"routeType": classified}
            if payrollIntent or tripIntent or tripDetails:
                lastRoute = str(sessionVars.get("lastRouteType") or "PAYROLL_ONLY")
                if not lastRoute.startswith("PAYROLL"):
                    lastRoute = "PAYROLL_ONLY"
                logger.info(f"[RouteNode] sticky PAYROLL -> {lastRoute}")
                if tripIntent:
                    return {"routeType": lastRoute, "tripIntent": True}
                return {"routeType": lastRoute}
            lastRoute = str(sessionVars.get("lastRouteType") or "PAYROLL_ONLY")
            if not lastRoute.startswith("PAYROLL"):
                lastRoute = "PAYROLL_ONLY"
            return {"routeType": lastRoute}

        if tripIntent and not payrollIntent:
            return {"routeType": "RAG_ONLY"}

        if policyIntent and not (payrollIntent or tripIntent):
            return {"routeType": "RAG_ONLY"}

        if payrollIntent or tripIntent or tripDetails:
            return {"routeType": "PAYROLL_ONLY", "tripIntent": tripIntent}

        if lastRouteType == "RAG_ONLY" and not (payrollIntent or tripIntent or tripDetails):
            if chatIntent:
                return {"routeType": "CHAT_ONLY"}
            return {"routeType": "RAG_ONLY"}

        if chatIntent:
            return {"routeType": "CHAT_ONLY"}

        if not (payrollIntent or policyIntent or tripIntent or tripDetails):
            classified = self.internalClassifyFallback(q)
            if classified == "CHAT_ONLY":
                return {"routeType": "CHAT_ONLY"}

        if tripIntent and not policyIntent:
            return {"routeType": "PAYROLL_ONLY", "tripIntent": True}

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
