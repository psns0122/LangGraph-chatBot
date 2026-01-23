import time
import logging
from typing import Callable, Dict, Any

from langgraph.graph import StateGraph, START, END

from application.graph.GraphState import GraphState

# Node Imports
from application.nodes.PrepareNode import PrepareNode
from application.nodes.RouteNode import RouteNode
from application.nodes.CandidateSelectNode import CandidateSelectNode
from application.nodes.LLMDocSelectNode import LLMDocSelectNode
from application.nodes.RetrievePolicyNode import RetrievePolicyNode
from application.nodes.VerifyRagNode import VerifyRagNode
from application.nodes.SynthesizeAnswerNode import SynthesizeAnswerNode
from application.nodes.GeneratePayrollStubNode import GeneratePayrollStubNode
from application.nodes.FinalizeNode import FinalizeNode

logger = logging.getLogger("ChatGraph")

def internalWrapNode(nodeName: str, fn: Callable[[GraphState], Dict[str, Any]]):
    """
    공통 노드 실행 래퍼
    - 어떤 노드가 실행됐는지(start/end)
    - 소요 시간(durMs)
    - sessionId
    를 서버 로그로 남긴다.
    """
    def runner(state: GraphState):
        started = time.time()

        logger.info(f"[node: 🟢] {nodeName} start")
        out = fn(state)  # 노드 실행
        durMs = int((time.time() - started) * 1000)
        logger.info(f"[node: 🟠] {nodeName} stop / durMs={durMs} ms")

        return out

    return runner


class ChatGraph:
    """
    BRIQUE ChatBot - LangGraph 워크플로우(노란 포스트잇)

    전체 흐름(현재 슬라이스):
      1) prepare
         - 세션/히스토리 초기화, userQuestion 정리, 기본 state 세팅
      2) route
         - 질문 의도를 분류하여 routeType 결정
         - 예: PAYROLL_TRIP(출장비/급여계산 성격) vs RAG_ONLY(문서 질의)
      3-A) payrollStub (routeType == PAYROLL_TRIP)
         - (현재는 stub) 계산/급여/출장비 관련 임시 응답 생성
         - 다음 슬라이스에서 SlotExtract → TripPolicyLookup → Calculate로 확장 예정
      3-B) candidateSelect (routeType != PAYROLL_TRIP)
         - 1차 후보 문서/카드 선택(벡터스토어/메타 기반 후보군)
      4) llmSelect
         - 후보군을 LLM이 재랭킹(우선순위 결정)
      5) retrievePolicy
         - 최상위 문서(들)에서 실제 정책/본문 컨텍스트(RAG context) 추출
      6) verifyRag
         - 컨텍스트 충분성 검사
         - 부족하면 shouldExpand=True로 설정하여 candidateSelect(3-B)로 되돌아가 확장 검색
      7) synthesize
         - 최종 답변 합성(근거 기반 응답)
      8) finalize
         - 출력 포맷 정리, history 저장/요약 등 후처리
    """

    def __init__(self) -> None:
        # 공통 준비/라우팅
        self.prepareNode = PrepareNode()
        self.routeNode = RouteNode()

        # RAG 파이프라인 노드들
        self.candidateSelectNode = CandidateSelectNode()
        self.llmDocSelectNode = LLMDocSelectNode()
        self.retrievePolicyNode = RetrievePolicyNode()
        self.verifyRagNode = VerifyRagNode()
        self.synthesizeAnswerNode = SynthesizeAnswerNode()

        # 계산/출장비(현재는 stub)
        self.generatePayrollStubNode = GeneratePayrollStubNode()

        # 공통 마무리
        self.finalizeNode = FinalizeNode()

        self.compiled = self.internalBuild()

    def internalBuild(self):
        builder = StateGraph(GraphState)

        # ---- Nodes (로그 래퍼 포함) ----
        builder.add_node("prepare", internalWrapNode("prepare", self.prepareNode.run))
        builder.add_node("route", internalWrapNode("route", self.routeNode.run))

        builder.add_node("candidateSelect", internalWrapNode("candidateSelect", self.candidateSelectNode.run))
        builder.add_node("llmSelect", internalWrapNode("llmSelect", self.llmDocSelectNode.run))
        builder.add_node("retrievePolicy", internalWrapNode("retrievePolicy", self.retrievePolicyNode.run))
        builder.add_node("verifyRag", internalWrapNode("verifyRag", self.verifyRagNode.run))
        builder.add_node("synthesize", internalWrapNode("synthesize", self.synthesizeAnswerNode.run))

        builder.add_node("payrollStub", internalWrapNode("payrollStub", self.generatePayrollStubNode.run))
        builder.add_node("finalize", internalWrapNode("finalize", self.finalizeNode.run))

        # ---- Edges ----
        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "route")

        # route 결과에 따라 분기
        def pickBranch(state: GraphState) -> str:
            routeType = state.get("routeType", "RAG_ONLY")
            # PAYROLL_ONLY는 문서근거가 없어도 계산 가능 → 바로 계산 노드
            if routeType == "PAYROLL_ONLY":
                return "payrollStub"
            # PAYROLL_TRIP은 규정 근거가 필요할 수 있음 → RAG 파이프라인 먼저
            return "candidateSelect"

        builder.add_conditional_edges("route", pickBranch)

        # RAG 흐름
        builder.add_edge("candidateSelect", "llmSelect")
        builder.add_edge("llmSelect", "retrievePolicy")
        builder.add_edge("retrievePolicy", "verifyRag")

        # verify 결과에 따라 루프 또는 다음 단계
        def afterVerify(state: GraphState) -> str:
            if state.get("shouldExpand"):
                return "candidateSelect"

            routeType = state.get("routeType", "RAG_ONLY")
            # PAYROLL_TRIP은 근거(context) 기반으로 "계산 답변"을 만들어야 함
            if routeType == "PAYROLL_TRIP":
                return "payrollStub"

            return "synthesize"

        builder.add_conditional_edges("verifyRag", afterVerify)

        builder.add_edge("synthesize", "finalize")
        builder.add_edge("payrollStub", "finalize")

        builder.add_edge("finalize", END)

        return builder.compile()

    def invoke(self, state: GraphState) -> GraphState:
        """외부(서비스/어플리케이션)에서 그래프를 실행할 때 호출"""
        return self.compiled.invoke(state)
