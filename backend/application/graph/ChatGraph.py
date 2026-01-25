import time
import logging
from typing import Callable, Dict, Any

from langgraph.graph import StateGraph, START, END

from application.graph.GraphState import GraphState

# Node Imports
from application.nodes.PrepareNode import PrepareNode
from application.nodes.IntentRouterNode import IntentRouterNode
from application.nodes.CandidateSelectNode import CandidateSelectNode
from application.nodes.LLMDocSelectNode import LLMDocSelectNode
from application.nodes.RetrievePolicyNode import RetrievePolicyNode
from application.nodes.VerifyRagNode import VerifyRagNode
from application.nodes.SynthesizeAnswerNode import SynthesizeAnswerNode
from application.nodes.SlotExtractNode import SlotExtractNode
from application.nodes.TripExtractNode import TripExtractNode
from application.nodes.SmallTalkNode import SmallTalkNode
from application.nodes.AssumptionEngineNode import AssumptionEngineNode
from application.nodes.TripCostEstimateNode import TripCostEstimateNode
from application.nodes.PayrollEstimateNode import PayrollEstimateNode
from application.nodes.AggregateEstimateNode import AggregateEstimateNode
from application.nodes.ResponseComposerNode import ResponseComposerNode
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
      3-A) slotExtract (routeType == PAYROLL_*)
         - LLM 슬롯 추출(급여 계산용 상태 유지)
      3-B) payrollCalc
         - 급여 계산 결과 생성
      3-C) candidateSelect (routeType == RAG_ONLY)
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
        self.intentRouterNode = IntentRouterNode()

        # RAG 파이프라인 노드들
        self.candidateSelectNode = CandidateSelectNode()
        self.llmDocSelectNode = LLMDocSelectNode()
        self.retrievePolicyNode = RetrievePolicyNode()
        self.verifyRagNode = VerifyRagNode()
        self.synthesizeAnswerNode = SynthesizeAnswerNode()

        # 계산/출장비
        self.slotExtractNode = SlotExtractNode()
        self.tripExtractNode = TripExtractNode()
        self.smallTalkNode = SmallTalkNode()
        self.assumptionEngineNode = AssumptionEngineNode()
        self.tripCostEstimateNode = TripCostEstimateNode()
        self.payrollEstimateNode = PayrollEstimateNode()
        self.aggregateEstimateNode = AggregateEstimateNode()
        self.responseComposerNode = ResponseComposerNode()

        # 공통 마무리
        self.finalizeNode = FinalizeNode()

        self.compiled = self.internalBuild()

    def internalBuild(self):
        builder = StateGraph(GraphState)

        # ---- Nodes (로그 래퍼 포함) ----
        builder.add_node("prepare", internalWrapNode("prepare", self.prepareNode.run))
        builder.add_node("intentRouter", internalWrapNode("intentRouter", self.intentRouterNode.run))

        builder.add_node("candidateSelect", internalWrapNode("candidateSelect", self.candidateSelectNode.run))
        builder.add_node("llmSelect", internalWrapNode("llmSelect", self.llmDocSelectNode.run))
        builder.add_node("retrievePolicy", internalWrapNode("retrievePolicy", self.retrievePolicyNode.run))
        builder.add_node("verifyRag", internalWrapNode("verifyRag", self.verifyRagNode.run))
        builder.add_node("synthesize", internalWrapNode("synthesize", self.synthesizeAnswerNode.run))

        builder.add_node("slotExtract", internalWrapNode("slotExtract", self.slotExtractNode.run))
        builder.add_node("tripExtract", internalWrapNode("tripExtract", self.tripExtractNode.run))
        builder.add_node("assumptionEngine", internalWrapNode("assumptionEngine", self.assumptionEngineNode.run))
        builder.add_node("tripEstimate", internalWrapNode("tripEstimate", self.tripCostEstimateNode.run))
        builder.add_node("payrollEstimate", internalWrapNode("payrollEstimate", self.payrollEstimateNode.run))
        builder.add_node("aggregateEstimate", internalWrapNode("aggregateEstimate", self.aggregateEstimateNode.run))
        builder.add_node("responseCompose", internalWrapNode("responseCompose", self.responseComposerNode.run))
        builder.add_node("smallTalk", internalWrapNode("smallTalk", self.smallTalkNode.run))
        builder.add_node("finalize", internalWrapNode("finalize", self.finalizeNode.run))

        # ---- Edges ----
        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "intentRouter")
        builder.add_edge("intentRouter", "tripExtract")

        # route 결과에 따라 분기
        def pickBranch(state: GraphState) -> str:
            intentType = state.get("intentType", "UNKNOWN")
            if intentType == "SMALL_TALK":
                return "smallTalk"
            if intentType == "PAYROLL":
                return "slotExtract"
            if intentType == "TRIP_COST":
                return "slotExtract"
            return "candidateSelect"

        builder.add_conditional_edges("tripExtract", pickBranch)

        # RAG 흐름
        builder.add_edge("candidateSelect", "llmSelect")
        builder.add_edge("llmSelect", "retrievePolicy")
        builder.add_edge("retrievePolicy", "verifyRag")

        def afterSlotExtract(state: GraphState) -> str:
            intentType = state.get("intentType", "UNKNOWN")
            if intentType == "PAYROLL":
                return "payrollEstimate"
            if intentType == "TRIP_COST":
                return "candidateSelect"
            return "candidateSelect"

        builder.add_conditional_edges("slotExtract", afterSlotExtract)

        builder.add_edge("payrollEstimate", "responseCompose")

        # verify 결과에 따라 루프 또는 다음 단계
        def afterVerify(state: GraphState) -> str:
            if state.get("shouldExpand"):
                return "candidateSelect"
            intentType = state.get("intentType", "UNKNOWN")
            if intentType == "TRIP_COST":
                return "tripEstimate"
            return "synthesize"

        builder.add_conditional_edges("verifyRag", afterVerify)

        builder.add_edge("tripEstimate", "assumptionEngine")
        builder.add_edge("assumptionEngine", "payrollEstimate")
        builder.add_edge("payrollEstimate", "aggregateEstimate")
        builder.add_edge("aggregateEstimate", "responseCompose")

        builder.add_edge("synthesize", "responseCompose")
        builder.add_edge("responseCompose", "finalize")
        builder.add_edge("finalize", END)

        return builder.compile()

    def invoke(self, state: GraphState) -> GraphState:
        """외부(서비스/어플리케이션)에서 그래프를 실행할 때 호출"""
        return self.compiled.invoke(state)
