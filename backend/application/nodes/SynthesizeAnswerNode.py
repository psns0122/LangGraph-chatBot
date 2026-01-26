import os
import time
import logging
from pathlib import Path
from typing import Dict, Any, List

from application.graph.GraphState import GraphState
from application.nodes.intent_utils import looks_like_site_fee, normalize_text
from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

logger = logging.getLogger("SynthesizeAnswerNode")


def internalFormatSourcesMini(sources: List[Dict[str, Any]], limit: int = 5) -> List[str]:
    seen = set()
    out: List[str] = []
    for s in sources or []:
        src = str(s.get("source") or "").strip()
        page = s.get("page", None)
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


class SynthesizeAnswerNode:
    def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
        apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
        if not apiKey:
            raise RuntimeError("GOOGLE_API_KEY is missing")
        self.client = genai.Client(api_key=apiKey)
        self.model = model

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        qLower = normalize_text(q)
        context = (state.get("ragContext") or "").strip()
        sources = state.get("sources") or []
        srcMini = internalFormatSourcesMini(sources, limit=5)

        def internalBuildFallbackDraft(prefix: str) -> str:
            if not context:
                return (
                    f"{prefix}\n"
                    f"- 질문: {q}\n"
                    "- 자료에서 근거를 찾지 못했습니다. (PDF 적재/인덱스/라우팅 확인 필요)"
                )

            preview = context[:1200]
            srcLine = (" / ".join(srcMini)) if srcMini else "(출처 없음)"
            return (
                f"{prefix}\n\n"
                f"[질문]\n{q}\n\n"
                f"[근거 미리보기]\n{preview}\n\n"
                f"근거: {srcLine}"
            )

        # 근거가 없으면 LLM 호출 자체를 안 함
        if not context:
            return {"answerDraft": internalBuildFallbackDraft("자료에서 관련 근거를 찾지 못했습니다."), "synthesizeFailed": False}

        prompt = (
            "너는 사내 규정 챗봇이다.\n"
            "아래 [근거] 안에서만 답하되, 사람이 읽기 쉽게 짧게 정리해라.\n"
            "- 핵심 항목 3~6개 불릿\n"
            "- 질문이 '얼마'를 묻는 경우 금액/수당을 최우선으로 요약\n"
            "- 불필요한 일반 규정(항공/통신비 등)은 생략 가능\n"
            "- 마지막에 '근거:'로 파일명/페이지를 짧게(절대경로 금지)\n"
            "과장/추측 금지. 공손하게.\n\n"
            f"[질문]\n{q}\n\n"
            f"[근거]\n{context[:3500]}\n\n"
            f"[근거 후보]\n- " + "\n- ".join(srcMini) + "\n"
        )

        lastErr: Exception | None = None

        # 503 같은 서버 과부하는 1~2번만 짧게 재시도
        for attempt in range(2):
            try:
                resp = self.client.models.generate_content(
                    model=self.model,
                    contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                    config=types.GenerateContentConfig(
                        temperature=0.3,
                        max_output_tokens=700,
                    ),
                )
                text = (resp.text or "").strip()
                if not text:
                    return {"answerDraft": internalBuildFallbackDraft("답변 생성에 실패해서 근거만 제공됩니다."), "synthesizeFailed": True}

                # ⚠️ 근거를 여기서 “또” 붙이면 중복되기 쉬움 → LLM이 이미 '근거:'를 쓰게 했으니, 여기서는 추가로 붙이지 않음
                if looks_like_site_fee(qLower):
                    followup = "다음달 월급에 사이트비를 포함해서 미리 계산하려면 원래 연봉을 알려주세요."
                    text = f"{text}\n\n{followup}"

                return {"answerDraft": text, "synthesizeFailed": False}

            except genaiErrors.ClientError as e:
                # 429(RESOURCE_EXHAUSTED) = 쿼터 초과 → 500 던지지 말고 정상 응답으로 끝내기
                status = getattr(e, "status_code", None)
                msg = str(e)
                logger.warning(f"[SynthesizeAnswerNode] ClientError status={status} msg={msg}")

                if status == 429 or "RESOURCE_EXHAUSTED" in msg:
                    return {
                        "answerDraft": internalBuildFallbackDraft("API 토큰이 부족하여 문서 요약 서비스 제공이 어렵습니다.\n 내일 다시 시도해주시기 바랍니다."),
                        "synthesizeFailed": True,
                        "llmQuotaExceeded": True,
                    }

                # 그 외 4xx도 fallback
                return {"answerDraft": internalBuildFallbackDraft("LLM 호출이 거절되어 근거만 제공됩니다."), "synthesizeFailed": True}

            except genaiErrors.ServerError as e:
                # 503 overload → 짧게 재시도 후 fallback
                lastErr = e
                logger.warning(f"[SynthesizeAnswerNode] ServerError attempt={attempt+1} err={e}")
                time.sleep(0.6 * (attempt + 1))
                continue

            except Exception as e:
                lastErr = e
                logger.exception(f"[SynthesizeAnswerNode] unexpected error: {e}")
                break

        # 여기까지 오면(대부분 503 재시도 실패) fallback
        return {
            "answerDraft": internalBuildFallbackDraft(f"LLM 서버가 불안정해서(예: 503) 근거만 제공됩니다. err={type(lastErr).__name__ if lastErr else 'unknown'}"),
            "synthesizeFailed": True,
        }
