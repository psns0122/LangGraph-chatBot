from langgraph.graph import StateGraph, START, END
from backend.application.graph.GraphState import GraphState
from backend.application.nodes.PrepareNode import PrepareNode
from backend.application.nodes.RouteNode import RouteNode
from backend.application.nodes.GenerateRagStubNode import GenerateRagStubNode
from backend.application.nodes.GeneratePayrollStubNode import GeneratePayrollStubNode
from backend.application.nodes.FinalizeNode import FinalizeNode

class ChatGraph:
    def __init__(self) -> None:
        self.prepareNode = PrepareNode()
        self.routeNode = RouteNode()
        self.generateRagStubNode = GenerateRagStubNode()
        self.generatePayrollStubNode = GeneratePayrollStubNode()
        self.finalizeNode = FinalizeNode()
        self.compiled = self.internalBuild()

    def internalBuild(self):
        builder = StateGraph(GraphState)

        builder.add_node("prepare", self.prepareNode.run)
        builder.add_node("route", self.routeNode.run)
        builder.add_node("ragStub", self.generateRagStubNode.run)
        builder.add_node("payrollStub", self.generatePayrollStubNode.run)
        builder.add_node("finalize", self.finalizeNode.run)

        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "route")

        def pickBranch(state: GraphState) -> str:
            routeType = state.get("routeType", "RAG_ONLY")
            return "payrollStub" if routeType == "PAYROLL_TRIP" else "ragStub"

        builder.add_conditional_edges("route", pickBranch)

        builder.add_edge("ragStub", "finalize")
        builder.add_edge("payrollStub", "finalize")
        builder.add_edge("finalize", END)

        return builder.compile()

    def invoke(self, state: GraphState) -> GraphState:
        return self.compiled.invoke(state)
