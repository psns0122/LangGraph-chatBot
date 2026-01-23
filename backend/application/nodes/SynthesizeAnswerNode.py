from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Dict, Any, List, Tuple

from application.graph.GraphState import GraphState

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

logger = logging.getLogger("SynthesizeAnswerNode")


def internalDedupeSources(sources: List[Dict[str, Any]], limit: int = 5) -> List[str]:
    seen = set()
    out: List[str] = []
    for s in sources or []:
        src = str(s.get("source", "")).strip()
        page = s.get("page", "")
        if not src:
            continue
        key = (src, page)
        if key in seen:
            continue
        seen.add(key)
        out.append(f"{Path(src).name} p.{page}")
        if len(out) >= limit:
            break
    return out


def internalFallbackAnswer(q: str, context: str, srcShort: List[str]) -> str:
    # LLM 실패 시 최소한으로 보기 좋게
    lines = [x.strip() for x in (context or "").splitlines() if x.strip()]
    bullets: List[str] = []
    for x in lines:
        x = x.replace("•", "").strip()
        if len(x) < 10:
            continue
        bullets.append(x)
        if len(bullets) >= 6:
            break

    if not bullets:
        bullets = [(context or "")[:280]]

    text = "규정에서 확인되는 내용만 간단히 정리해줄게.\n\n"
    text += "\n".join([f"• {b}" for b in bullets])
    if srcShort:
        text += "\n\n근거: " + ", ".join(srcShort)
    return text


class SynthesizeAnswerNode:
    """
    SynthesizeAnswerNode (LLM 합성)
    - RAG로 모은 근거(ragContext + sources)를 LLM에 맡겨 자연스럽게 답변 생성
    - 실패 시 fallback(짧은 bullet)로 반환
    """

    def __init__(self) -> None:
        self.client = genai.Client()  # GOOGLE_API_KEY는 환경변수/설정에 이미 있다고 가정
        self.model = "gemini-2.5-flash-lite"

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        context = (state.get("ragContext") or "").strip()
        sources = state.get("sources") or []

        if not context:
            return {"answerDraft": "자료에서 바로 답할 근거를 못 찾았어. 질문을 조금만 더 구체적으로 말해줘."}

        srcShort = internalDedupeSources(sources, limit=5)

        prompt = (
            "너는 회사 규정(QA) 답변을 작성하는 어시스턴트다.\n"
            "아래 '근거' 범위 안에서만 답변해라. 추측 금지.\n"
            "가독성 좋게 답변해.\n"
            "단, 너무 길게 쓰지 말고 10~20줄 정도로 끝내라.\n"
            "마지막 줄에 근거 [근거출처 : 파일명/페이지] 를 한 줄로 붙여라.\n\n"
            f"[질문]\n{q}\n\n"
            f"[근거]\n{context}\n\n"
            f"[근거 출처]\n- " + "\n- ".join(srcShort) + "\n"
        )

        lastErr: Exception | None = None
        text = ""

        for attempt in range(2):
            try:
                resp = self.client.models.generate_content(
                    model=self.model,
                    contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                    config=types.GenerateContentConfig(
                        temperature=0.3,
                        max_output_tokens=500,
                    ),
                )
                text = (resp.text or "").strip()
                lastErr = None
                break
            except (genaiErrors.ServerError, genaiErrors.APIError) as e:
                lastErr = e
                logger.warning(f"[SynthesizeAnswerNode] LLM failed attempt={attempt+1} err={e}")
                time.sleep(0.4 * (attempt + 1))
            except Exception as e:
                lastErr = e
                logger.exception(f"[SynthesizeAnswerNode] unexpected error: {e}")
                break

        if lastErr is not None or not text:
            # fallback
            return {"answerDraft": internalFallbackAnswer(q, context, srcShort)}

        return {"answerDraft": text}
