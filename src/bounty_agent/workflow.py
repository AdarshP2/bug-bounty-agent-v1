"""LangGraph-based, read-only bounty opportunity discovery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .data_source import fetch_programs
from .models import PLATFORMS, Program


@dataclass(frozen=True)
class Opportunity:
    program: Program
    evidence: tuple[str, ...]
    review_notes: tuple[str, ...]


class DiscoveryState(TypedDict, total=False):
    platforms: tuple[str, ...]
    programs: list[Program]
    opportunities: list[Opportunity]


ProgramLoader = Callable[[tuple[str, ...]], list[Program]]


def _build_graph(program_loader: ProgramLoader):
    def load_programs(state: DiscoveryState) -> dict[str, list[Program]]:
        return {"programs": program_loader(state.get("platforms", PLATFORMS))}

    def assess_programs(state: DiscoveryState) -> dict[str, list[Opportunity]]:
        opportunities = []
        for program in state.get("programs", []):
            evidence = []
            if program.offers_bounties is True:
                evidence.append("platform marks this program as offering bounties")
            if program.max_reward is not None:
                evidence.append("snapshot includes a maximum reward")
            if not evidence:
                continue

            review_notes = [
                "verify current program rules, enrollment, and asset scope before acting"
            ]
            if program.is_public is not True:
                review_notes.append("public availability is not confirmed by the snapshot")
            if program.status != "open":
                review_notes.append("submission availability is not confirmed as open")
            if program.max_reward is None:
                review_notes.append("maximum payout is not specified in the snapshot")

            opportunities.append(
                Opportunity(
                    program=program,
                    evidence=tuple(evidence),
                    review_notes=tuple(review_notes),
                )
            )
        return {"opportunities": opportunities}

    graph = StateGraph(DiscoveryState)
    graph.add_node("load_programs", load_programs)
    graph.add_node("assess_programs", assess_programs)
    graph.add_edge(START, "load_programs")
    graph.add_edge("load_programs", "assess_programs")
    graph.add_edge("assess_programs", END)
    return graph.compile()


def discover_opportunities(
    platforms: tuple[str, ...] = PLATFORMS,
    *,
    program_loader: ProgramLoader = fetch_programs,
) -> list[Opportunity]:
    """Return programs with explicit bounty evidence, without taking external action."""
    state = _build_graph(program_loader).invoke({"platforms": platforms})
    return state.get("opportunities", [])
