"""The diagnosis as a LangGraph graph.

    search -> diagnose -> check -> done
                 ^          |
                 +----------+  once more, with the reasons for the rejection

The check does not ask a model. It verifies that the fault exists, that quotes are really in the
manual and that no part number was made up. Only a diagnosis that passes becomes a work order.
"""

import re
from dataclasses import dataclass
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent.model import Case, Diagnoser, Diagnosis, ModelUnavailable, get_diagnoser
from app.catalog import SKILLS
from app.library import Section, get_section, search, sections

TRIES = 2


class State(TypedDict, total=False):
    case: Case
    sections: list[Section]
    diagnosis: Diagnosis
    objections: list[str]
    tries: int
    cost: float
    model: str


@dataclass(frozen=True)
class Outcome:
    diagnosis: Diagnosis
    model: str
    cost_usd: float


def _search(state: State) -> State:
    case = state["case"]
    signs = [f"{item['name']} {item['direction']}" for item in case.symptoms]
    query = ". ".join(signs + [f"{name} stays normal" for name in case.normal])
    ranked = [section for section, _ in search(query, case.machine, limit=20)]
    # A manual has few fault sections, so all of them go along, best match first.
    faults = [section for section in ranked if section.is_fault]
    faults += [s for s in sections(case.machine) if s.is_fault and s not in faults]
    return {"sections": faults, "objections": [], "tries": 0, "cost": 0.0}


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().rstrip(".").lower()


def objections_to(diagnosis: Diagnosis, case: Case, given: list[Section]) -> list[str]:
    """Reasons why this diagnosis cannot be used. Empty when it can."""
    problems = []
    known = {section.id: section for section in given}
    if diagnosis.fault is not None and diagnosis.fault not in known:
        problems.append(f"{diagnosis.fault} is not one of the fault sections")
    if diagnosis.fault is not None and not diagnosis.evidence:
        problems.append("The diagnosis names a fault but quotes no evidence")
    for item in diagnosis.evidence:
        section = known.get(item.section)
        if section is None:
            problems.append(f"Evidence cites {item.section}, which was not provided")
        elif not _plain(item.quote) or _plain(item.quote) not in _plain(section.text):
            problems.append(f'"{item.quote}" is not in {item.section}')
    everything = _plain(" ".join(section.text for section in given))
    problems += [
        f"{part} is not a part from the manual"
        for part in diagnosis.parts
        if _plain(part) not in everything
    ]
    problems += [
        f"{skill} is not a known skill" for skill in diagnosis.skills if skill not in SKILLS
    ]
    if not diagnosis.skills:
        problems.append("No skill is named, so nobody can be assigned")
    if not diagnosis.steps:
        problems.append("There are no steps")
    if not 0 < diagnosis.hours <= 40:
        problems.append("The working time is not plausible")
    return problems


def build_graph(diagnoser: Diagnoser):
    def diagnose(state: State) -> State:
        found, usage = diagnoser.diagnose(state["case"], state["sections"], state["objections"])
        return {
            "diagnosis": found,
            "tries": state["tries"] + 1,
            "cost": state["cost"] + usage.cost_usd,
            "model": usage.model,
        }

    def check(state: State) -> State:
        return {"objections": objections_to(state["diagnosis"], state["case"], state["sections"])}

    def after_check(state: State) -> str:
        return "diagnose" if state["objections"] and state["tries"] < TRIES else END

    graph = StateGraph(State)
    graph.add_node("search", _search)
    graph.add_node("diagnose", diagnose)
    graph.add_node("check", check)
    graph.add_edge(START, "search")
    graph.add_edge("search", "diagnose")
    graph.add_edge("diagnose", "check")
    graph.add_conditional_edges("check", after_check, ["diagnose", END])
    return graph.compile()


def diagnose(case: Case, diagnoser: Diagnoser | None = None) -> Outcome:
    state = build_graph(diagnoser or get_diagnoser()).invoke({"case": case})
    if state["objections"]:
        raise ModelUnavailable("The diagnosis did not pass the check: " + state["objections"][0])
    return Outcome(state["diagnosis"], state["model"], state["cost"])


def safety_step(machine: str) -> str:
    return get_section(f"{machine}#safety").text.split(". ")[0].strip() + "."
