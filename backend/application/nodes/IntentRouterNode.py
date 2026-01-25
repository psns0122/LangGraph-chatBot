import os
import logging
from typing import Dict, Any, Optional, List

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

from application.graph.GraphState import GraphState
from domain.ChatModels import IntentRouteResult

logger = logging.getLogger("IntentRouterNode")


def internalNormalizeQuestion(text: str) -> str:
    normalized = (text or "").strip().lower()
    normalized = normalized.replace("우러급", "월급")
    normalized = normalized.replace("우월급", "월급")
    return normalized


def internalContainsAny(text: str, keywords: List[str]) -> bool:
    return any(k in text for k in keywords)


class IntentRouterNode:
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
            "너는 사내 챗봇 질문 분류기다.\n"
            "다음 중 하나만 출력해라: TRIP_COST, PAYROLL, FLEXIBLE_WORK, WELFARE, POLICY, SMALL_TALK.\n"
            "의미 없는 설명은 금지.\n\n"
            f"[질문]\n{q}\n"
        )

        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    max_output_tokens=20,
                ),
            )
            text = (resp.text or "").strip().upper()
            for label in ["TRIP_COST", "PAYROLL", "FLEXIBLE_WORK", "WELFARE", "POLICY", "SMALL_TALK"]:
                if label in text:
                    return label
            return None
        except genaiErrors.ClientError as e:
            logger.warning(f"[IntentRouterNode] classify ClientError: {e}")
        except Exception as e:
            logger.exception(f"[IntentRouterNode] classify unexpected: {e}")
        return None

    def run(self, state: GraphState) -> Dict[str, Any]:
        q = state.get("userQuestion", "")
        qLower = internalNormalizeQuestion(q)
        sessionId = state.get("sessionId", "-")

        isTrip = internalContainsAny(qLower, ["출장", "출장비", "일비", "여비"])
        isPayroll = internalContainsAny(qLower, ["연봉", "월급", "급여", "세전", "세후", "실수령", "공제"])
        isFlexible = internalContainsAny(qLower, ["시차출근", "유연근무", "탄력근무"])
        isWelfare = internalContainsAny(qLower, ["복리후생", "복지", "식대", "경조", "지원"])
        isPolicy = internalContainsAny(qLower, ["취업규칙", "규정", "매뉴얼", "보안", "교육"])
        isSmallTalk = internalContainsAny(qLower, ["안녕", "하이", "hello", "ㅎ", "ㅋㅋ", "심심", "잡담", "끝말잇기"])

        intentType = "UNKNOWN"
        confidence = 0.5
        requiredActions: List[str] = []

        if isTrip:
            intentType = "TRIP_COST"
            confidence = 0.75
            requiredActions = ["RAG_TRIP", "TRIP_ESTIMATE"]
        elif isPayroll:
            intentType = "PAYROLL"
            confidence = 0.7
            requiredActions = ["PAYROLL_ESTIMATE"]
        elif isFlexible:
            intentType = "FLEXIBLE_WORK"
            confidence = 0.7
            requiredActions = ["RAG_POLICY"]
        elif isWelfare:
            intentType = "WELFARE"
            confidence = 0.7
            requiredActions = ["RAG_POLICY"]
        elif isPolicy:
            intentType = "POLICY"
            confidence = 0.6
            requiredActions = ["RAG_POLICY"]
        elif isSmallTalk:
            intentType = "SMALL_TALK"
            confidence = 0.6
            requiredActions = ["SMALL_TALK"]
        else:
            fallback = self.internalClassifyFallback(q)
            if fallback:
                intentType = fallback
                confidence = 0.55
                if intentType == "SMALL_TALK":
                    requiredActions = ["SMALL_TALK"]
                elif intentType == "PAYROLL":
                    requiredActions = ["PAYROLL_ESTIMATE"]
                elif intentType == "TRIP_COST":
                    requiredActions = ["RAG_TRIP", "TRIP_ESTIMATE"]
                else:
                    requiredActions = ["RAG_POLICY"]

        logger.info(f"[IntentRouterNode] sessionId={sessionId} intent={intentType} conf={confidence}")

        routeType = "RAG_ONLY"
        if intentType == "PAYROLL":
            routeType = "PAYROLL_ONLY"
        elif intentType == "SMALL_TALK":
            routeType = "CHAT_ONLY"

        result = IntentRouteResult(
            intentType=intentType,
            confidence=confidence,
            requiredActions=requiredActions,
        )

        return {
            "intentType": result.intentType,
            "intentConfidence": result.confidence,
            "requiredActions": result.requiredActions,
            "routeType": routeType,
            "tripIntent": intentType == "TRIP_COST",
        }
