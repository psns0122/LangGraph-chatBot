import json
import os
from typing import Dict, Any
from pathlib import Path

from application.graph.GraphState import GraphState

from google import genai
from google.genai import types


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

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        candidates = state.get("candidateDocs") or []

        print("[LLMDocSelectNode] candidateDocs sample =", (candidates[0] if candidates else None))
        print("[LLMDocSelectNode] candidateDocs keys =", (list(candidates[0].keys()) if candidates else None))


        # 후보가 없으면 선택 불가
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

        # 후보에 없는 fileName이면 제거(가드레일)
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