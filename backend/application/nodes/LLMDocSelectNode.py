import json
import os
import re
from typing import Dict, Any
from pathlib import Path
from application.graph.GraphState import GraphState

from google.genai import errors as genaiErrors
from google import genai
from google.genai import types
import logging

logger = logging.getLogger("LLMDocSelectNode")

def internalPickFileName(c: Dict) -> str:
    # 후보 딕셔너리에서 fileName을 최대한 복구
    fn = (c.get("fileName") or c.get("filename") or "").strip()
    if fn:
        return Path(fn).name  # 혹시 경로면 파일명만

    src = (c.get("source") or c.get("path") or "").strip()
    if src:
        return Path(src).name

    return ""


class LLMDocSelectNode:
    def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
        apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
        if not apiKey:
            raise RuntimeError("GOOGLE_API_KEY is missing")
        self.client = genai.Client(api_key=apiKey)
        self.model = model

    # def run(self, state: GraphState) -> Dict:
    #     q = state.get("userQuestion", "")
    #     candidates = state.get("candidateDocs") or []
    #
    #     # 후보가 없으면 선택 불가
    #     if not candidates:
    #         return {"selectedDocs": [], "selectionReasons": {}, "docQueries": {}}
    #
    #     candidateText = "\n".join(
    #         [f"- {c.get('fileName')} | {c.get('title')} | {c.get('description')}" for c in candidates]
    #     )
    #
    #     schemaHint = {
    #         "selectedDocs": ["fileName"],
    #         "reasons": {"fileName": "short reason"},
    #         "queries": {"fileName": ["search query 1", "search query 2"]}
    #     }
    #
    #     prompt = (
    #         "너는 사내 규정 문서 라우터다.\n"
    #         "사용자 질문과 문서 후보 목록을 보고, 가장 관련 높은 문서 1~3개를 fileName으로 선택해라.\n"
    #         "그리고 문서별로 '왜 선택했는지' 1문장 이유와, 그 문서에서 찾을 검색 쿼리(2~5개)를 생성해라.\n"
    #         "반드시 JSON만 출력해라. 추가 설명 금지.\n\n"
    #         f"[질문]\n{q}\n\n"
    #         f"[후보 문서]\n{candidateText}\n\n"
    #         f"[출력 스키마 예시]\n{json.dumps(schemaHint, ensure_ascii=False)}"
    #     )
    #
    #     resp = self.client.models.generate_content(
    #         model=self.model,
    #         contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
    #         config=types.GenerateContentConfig(
    #             temperature=0.2,
    #             max_output_tokens=600,
    #         ),
    #     )
    #
    #     raw = (resp.text or "").strip()
    #     data = self.internalParseJson(raw)
    #
    #     selectedDocs = list(data.get("selectedDocs", []) or [])[:3]
    #     reasons = dict(data.get("reasons", {}) or {})
    #     queries = dict(data.get("queries", {}) or {})
    #
    #     # 후보에 없는 fileName이면 제거(가드레일)
    #     candidateSet = {c.get("fileName") for c in candidates if c.get("fileName")}
    #     selectedDocs = [x for x in selectedDocs if x in candidateSet]
    #
    #     # 선택이 비면 fallback: 후보 1개
    #     if not selectedDocs and candidates:
    #         first = candidates[0].get("fileName")
    #         if first:
    #             selectedDocs = [first]
    #             reasons[first] = reasons.get(first, "후보 중 질문과 가장 관련도가 높아 보이는 문서")
    #             queries[first] = queries.get(first, [q])
    #
    #     return {
    #         "selectedDocs": selectedDocs,
    #         "selectionReasons": reasons,
    #         "docQueries": queries,
    #     }

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        candidates = state.get("candidateDocs") or []

        if not candidates:
            return {"selectedDocs": [], "selectionReasons": {}, "docQueries": {}}

        candidateText = "\n".join(
            [f"- {c.get('fileName')} | {c.get('title')} | {c.get('description')}" for c in candidates]
        )

        schemaHint = {
            "selectedDocs": ["fileName"],
            "reasons": {"fileName": "short reason"},
            "queries": {"fileName": ["search query 1", "search query 2"]}
        }

        prompt = (
            "너는 사내 규정 문서 라우터다.\n"
            "사용자 질문과 문서 후보 목록을 보고, 가장 관련 높은 문서 1~3개를 fileName으로 선택해라.\n"
            "그리고 문서별로 '왜 선택했는지' 1문장 이유와, 그 문서에서 찾을 검색 쿼리(2~5개)를 생성해라.\n"
            "반드시 JSON만 출력해라. 추가 설명 금지.\n\n"
            f"[질문]\n{q}\n\n"
            f"[후보 문서]\n{candidateText}\n\n"
            f"[출력 스키마 예시]\n{json.dumps(schemaHint, ensure_ascii=False)}"
        )

        # --- 503/429 방어 + fallback ---
        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    max_output_tokens=600,
                ),
            )

            raw = (resp.text or "").strip()
            data = self.internalParseJson(raw)

            selectedDocs = list(data.get("selectedDocs", []) or [])[:3]
            reasons = dict(data.get("reasons", {}) or {})
            queries = dict(data.get("queries", {}) or {})

            # 후보에 없는 fileName이면 제거
            candidateSet = {c.get("fileName") for c in candidates if c.get("fileName")}
            selectedDocs = [x for x in selectedDocs if x in candidateSet]

            # 선택이 비면 fallback: 후보 1개
            if not selectedDocs and candidates:
                first = candidates[0].get("fileName")
                if first:
                    selectedDocs = [first]
                    reasons[first] = reasons.get(first, "후보 중 질문과 가장 관련도가 높아 보이는 문서")
                    queries[first] = queries.get(first, [q])

            return {
                "selectedDocs": selectedDocs,
                "selectionReasons": reasons,
                "docQueries": queries,
            }

        except genaiErrors.ClientError as e:
            # 429 RESOURCE_EXHAUSTED / quota, rate limit
            status = getattr(e, "status_code", None)
            msg = str(e)

            # retryDelay '38s' 같은 거 있으면 뽑기(없어도 됨)
            m = re.search(r"retry in ([0-9]+(\.[0-9]+)?)s", msg, re.IGNORECASE)
            retrySec = m.group(1) if m else None

            logger.warning(f"[LLMDocSelectNode] client error status={status} retrySec={retrySec} err={msg}")

            if status == 429:
                # 500 던지지 말고 “LLM 선택 스킵”으로 fallback
                # 후보 1개면 그거 선택, 아니면 상위 1~3개 그냥 사용(혹은 score순)
                fallbackSelected = [c.get("fileName") for c in candidates if c.get("fileName")][:3]
                return {
                    "selectedDocs": fallbackSelected,
                    "selectionReasons": {fn: "LLM 쿼터 초과로 후보 상위 문서를 사용" for fn in fallbackSelected},
                    "docQueries": {fn: [q] for fn in fallbackSelected},
                    "llmSelectFailed": True,
                    "llmSelectReason": f"quota exceeded, retry in {retrySec}s" if retrySec else "quota exceeded"
                }
            # 다른 ClientError면 일반 fallback
            raise

        except genaiErrors.ServerError as e:
            logger.warning(f"[LLMDocSelectNode] server error err={e}")
            # 503 overload도 똑같이 fallback
            fallbackSelected = [c.get("fileName") for c in candidates if c.get("fileName")][:3]
            return {
                "selectedDocs": fallbackSelected,
                "selectionReasons": {fn: "서버 과부하로 후보 상위 문서를 사용" for fn in fallbackSelected},
                "docQueries": {fn: [q] for fn in fallbackSelected},
                "llmSelectFailed": True,
                "llmSelectReason": "server overloaded"
            }

        except Exception as e:
            logger.exception(f"[LLMDocSelectNode] unexpected error: {e}")
            # 여기서도 fallback(절대 500으로 터뜨리지 말자)
            fallbackSelected = [c.get("fileName") for c in candidates if c.get("fileName")][:3]
            return {
                "selectedDocs": fallbackSelected,
                "selectionReasons": {fn: "예외 발생으로 후보 상위 문서를 사용" for fn in fallbackSelected},
                "docQueries": {fn: [q] for fn in fallbackSelected},
                "llmSelectFailed": True,
                "llmSelectReason": type(e).__name__
            }

    def internalParseJson(self, text: str) -> Dict[str, Any]:
        # 모델이 코드블럭을 붙여도 뽑아내기
        cleaned = text
        if "```" in cleaned:
            cleaned = cleaned.split("```")[1]
        cleaned = cleaned.strip()

        # 가장 바깥 {}만 잘라보기
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            cleaned = cleaned[start:end + 1]

        try:
            return json.loads(cleaned)
        except Exception:
            return {}