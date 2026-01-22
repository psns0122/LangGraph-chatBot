from typing import Dict
from application.graph.GraphState import GraphState

class SynthesizeAnswerNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        context = (state.get("ragContext") or "").strip()
        sources = state.get("sources") or []

        if not context:
            draft = (
                "자료에서 관련 근거를 찾지 못했어.\n"
                f"- 질문: {q}\n"
                "- 확인: data/docs 폴더에 PDF가 있는지, 인덱스(storage/chroma)가 생성됐는지 확인해줘."
            )
            return {"answerDraft": draft}

        # 너무 길면 잘라서 보여주기(Thin Slice 4)
        preview = context[:1200]
        srcLines = []
        for s in sources[:5]:
            srcLines.append(f"- #{s.get('rank')} {s.get('source')} p.{s.get('page')} (score={s.get('score')})")

        draft = (
            "찾은 근거(상위 청크) 기반으로 안내할게.\n\n"
            f"[질문]\n{q}\n\n"
            f"[근거 미리보기]\n{preview}\n\n"
            f"[출처]\n" + "\n".join(srcLines)
        )
        return {"answerDraft": draft}
