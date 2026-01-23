# # from __future__ import annotations
# #
# # import logging
# # import time
# # from pathlib import Path
# # from typing import Dict, Any, List, Tuple
# #
# # from application.graph.GraphState import GraphState
# #
# # from google import genai
# # from google.genai import types
# # from google.genai import errors as genaiErrors
# #
# # logger = logging.getLogger("SynthesizeAnswerNode")
# #
# #
# # def internalDedupeSources(sources: List[Dict[str, Any]], limit: int = 5) -> List[str]:
# #     seen = set()
# #     out: List[str] = []
# #     for s in sources or []:
# #         src = str(s.get("source", "")).strip()
# #         page = s.get("page", "")
# #         if not src:
# #             continue
# #         key = (src, page)
# #         if key in seen:
# #             continue
# #         seen.add(key)
# #         out.append(f"{Path(src).name} p.{page}")
# #         if len(out) >= limit:
# #             break
# #     return out
# #
# #
# # def internalFallbackAnswer(q: str, context: str, srcShort: List[str]) -> str:
# #     # LLM 실패 시 최소한으로 보기 좋게
# #     lines = [x.strip() for x in (context or "").splitlines() if x.strip()]
# #     bullets: List[str] = []
# #     for x in lines:
# #         x = x.replace("•", "").strip()
# #         if len(x) < 10:
# #             continue
# #         bullets.append(x)
# #         if len(bullets) >= 6:
# #             break
# #
# #     if not bullets:
# #         bullets = [(context or "")[:280]]
# #
# #     text = "규정에서 확인되는 내용만 간단히 정리해줄게.\n\n"
# #     text += "\n".join([f"• {b}" for b in bullets])
# #     if srcShort:
# #         text += "\n\n근거: " + ", ".join(srcShort)
# #     return text
# #
# #
# # class SynthesizeAnswerNode:
# #     """
# #     SynthesizeAnswerNode (LLM 합성)
# #     - RAG로 모은 근거(ragContext + sources)를 LLM에 맡겨 자연스럽게 답변 생성
# #     - 실패 시 fallback(짧은 bullet)로 반환
# #     """
# #
# #     def __init__(self) -> None:
# #         self.client = genai.Client()  # GOOGLE_API_KEY는 환경변수/설정에 이미 있다고 가정
# #         self.model = "gemini-2.5-flash-lite"
# #
# #     def run(self, state: GraphState) -> Dict:
# #         q = state.get("userQuestion", "")
# #         context = (state.get("ragContext") or "").strip()
# #         sources = state.get("sources") or []
# #
# #         if not context:
# #             return {"answerDraft": "자료에서 바로 답할 근거를 못 찾았어. 질문을 조금만 더 구체적으로 말해줘."}
# #
# #         srcShort = internalDedupeSources(sources, limit=5)
# #
# #         prompt = (
# #             "너는 회사 규정(QA) 답변을 작성하는 어시스턴트다.\n"
# #             "아래 '근거' 범위 안에서만 답변해라. 추측 금지.\n"
# #             "가독성 좋게 답변해.\n"
# #             "단, 너무 길게 쓰지 말고 10~20줄 정도로 끝내라.\n"
# #             "마지막 줄에 근거 [근거출처 : 파일명/페이지] 를 한 줄로 붙여라.\n\n"
# #             f"[질문]\n{q}\n\n"
# #             f"[근거]\n{context}\n\n"
# #             f"[근거 출처]\n- " + "\n- ".join(srcShort) + "\n"
# #         )
# #
# #         lastErr: Exception | None = None
# #         text = ""
# #
# #         for attempt in range(2):
# #             try:
# #                 resp = self.client.models.generate_content(
# #                     model=self.model,
# #                     contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
# #                     config=types.GenerateContentConfig(
# #                         temperature=0.3,
# #                         max_output_tokens=500,
# #                     ),
# #                 )
# #                 text = (resp.text or "").strip()
# #                 lastErr = None
# #                 break
# #             except (genaiErrors.ServerError, genaiErrors.APIError) as e:
# #                 lastErr = e
# #                 logger.warning(f"[SynthesizeAnswerNode] LLM failed attempt={attempt+1} err={e}")
# #                 time.sleep(0.4 * (attempt + 1))
# #             except Exception as e:
# #                 lastErr = e
# #                 logger.exception(f"[SynthesizeAnswerNode] unexpected error: {e}")
# #                 break
# #
# #         if lastErr is not None or not text:
# #             # fallback
# #             return {"answerDraft": internalFallbackAnswer(q, context, srcShort)}
# #
# #         return {"answerDraft": text}
#
#
# import os
# import logging
# from typing import Dict
# from application.graph.GraphState import GraphState
#
# from google import genai
# from google.genai import types
# from google.genai import errors as genaiErrors
#
# logger = logging.getLogger("SynthesizeAnswerNode")
#
# class SynthesizeAnswerNode:
#     def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
#         apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
#         if not apiKey:
#             raise RuntimeError("GOOGLE_API_KEY is missing")
#         self.client = genai.Client(api_key=apiKey)
#         self.model = model
#
#     def run(self, state: GraphState) -> Dict:
#         q = state.get("userQuestion", "")
#         context = (state.get("ragContext") or "").strip()
#         sources = state.get("sources") or []
#
#         # fallback 텍스트(LLM 실패/근거 없음 모두 커버)
#         def internalFallbackDraft() -> str:
#             if not context:
#                 return (
#                     "자료에서 관련 근거를 찾지 못했어.\n"
#                     f"- 질문: {q}\n"
#                     "- 확인: data/docs 폴더에 PDF가 있는지, 인덱스가 생성됐는지 확인해줘."
#                 )
#             preview = context[:1200]
#             srcLines = []
#             for s in sources[:5]:
#                 srcLines.append(f"- #{s.get('rank')} {s.get('source')} p.{s.get('page')} (score={s.get('score')})")
#             return (
#                 "찾은 근거(상위 청크) 기반으로 안내할게.\n\n"
#                 f"[질문]\n{q}\n\n"
#                 f"[근거 미리보기]\n{preview}\n\n"
#                 f"[출처]\n" + "\n".join(srcLines)
#             )
#
#         if not context:
#             return {"answerDraft": internalFallbackDraft(), "synthesizeFailed": False}
#
#         # LLM 합성 시도 (실패하면 fallback)
#         prompt = (
#             "너는 사내 규정 챗봇이다.\n"
#             "아래 [근거] 안에서만 답하되, 사람이 읽기 쉽게 짧게 정리해라.\n"
#             "- 1줄 요약\n"
#             "- 핵심 항목 5~10개 불릿\n"
#             "과장/추측 금지.\n\n"
#             f"[질문]\n{q}\n\n"
#             f"[근거]\n{context[:6000]}\n"
#         )
#
#         try:
#             resp = self.client.models.generate_content(
#                 model=self.model,
#                 contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
#                 config=types.GenerateContentConfig(
#                     temperature=0.3,
#                     max_output_tokens=700,
#                 ),
#             )
#             text = (resp.text or "").strip()
#             if not text:
#                 return {"answerDraft": internalFallbackDraft(), "synthesizeFailed": True}
#
#             # 출처 라인 짧게 붙이기
#             srcMini = []
#             for s in sources[:5]:
#                 src = (s.get("source") or "")
#                 page = s.get("page")
#                 srcMini.append(f"{src} p.{page}")
#             if srcMini:
#                 text += "\n\n근거: " + " / ".join(srcMini)
#
#             return {"answerDraft": text, "synthesizeFailed": False}
#
#         except (genaiErrors.ServerError, genaiErrors.TooManyRequestsError, Exception) as e:
#             logger.warning(f"[synthesize:fallback] err={type(e).__name__} msg={e}")
#             return {"answerDraft": internalFallbackDraft(), "synthesizeFailed": True}



import os
import time
import logging
from pathlib import Path
from typing import Dict, Any, List

from application.graph.GraphState import GraphState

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
            "- 핵심 항목 5~10개 불릿\n"
            "- 마지막에 '근거:'로 파일명/페이지를 짧게(절대경로 금지)\n"
            "과장/추측 금지.\n\n"
            f"[질문]\n{q}\n\n"
            f"[근거]\n{context[:6000]}\n\n"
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
