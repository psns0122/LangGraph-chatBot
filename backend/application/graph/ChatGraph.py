from langgraph.graph import StateGraph, START, END
from application.graph.GraphState import GraphState
from application.nodes.PrepareNode import PrepareNode
from application.nodes.RouteNode import RouteNode
from application.nodes.GeneratePayrollStubNode import GeneratePayrollStubNode
from application.nodes.RetrievePolicyNode import RetrievePolicyNode
from application.nodes.SynthesizeAnswerNode import SynthesizeAnswerNode
from application.nodes.FinalizeNode import FinalizeNode

class ChatGraph:
    def __init__(self) -> None:
        self.prepareNode = PrepareNode()
        self.routeNode = RouteNode()

        self.retrievePolicyNode = RetrievePolicyNode()
        self.synthesizeAnswerNode = SynthesizeAnswerNode()

        self.generatePayrollStubNode = GeneratePayrollStubNode()
        self.finalizeNode = FinalizeNode()
        self.compiled = self.internalBuild()

    def internalBuild(self):
        builder = StateGraph(GraphState)

        builder.add_node("prepare", self.prepareNode.run)
        builder.add_node("route", self.routeNode.run)

        builder.add_node("retrievePolicy", self.retrievePolicyNode.run)
        builder.add_node("synthesize", self.synthesizeAnswerNode.run)

        builder.add_node("payrollStub", self.generatePayrollStubNode.run)
        builder.add_node("finalize", self.finalizeNode.run)

        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "route")

        def pickBranch(state: GraphState) -> str:
            routeType = state.get("routeType", "RAG_ONLY")
            return "payrollStub" if routeType == "PAYROLL_TRIP" else "retrievePolicy"

        builder.add_conditional_edges("route", pickBranch)

        builder.add_edge("retrievePolicy", "synthesize")
        builder.add_edge("synthesize", "finalize")

        builder.add_edge("payrollStub", "finalize")

        builder.add_edge("finalize", END)

        return builder.compile()

    def invoke(self, state: GraphState) -> GraphState:
        return self.compiled.invoke(state)
