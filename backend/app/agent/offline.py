"""Diagnosis without a language model: compares the readings with the signs listed in the manual."""

from app.agent.model import Case, Diagnosis, Evidence, RuledOut, Usage
from app.library import Section


def _compare(case: Case, section: Section) -> tuple[float, list[str], list[str]]:
    """Score one fault and return the signs that agree and the reasons that speak against it."""
    seen = {symptom["name"]: symptom["direction"] for symptom in case.symptoms}
    score, agree, against, mentioned = 0.0, [], [], set()
    for sign in section.items("Signs"):
        name = next((n for n in [*seen, *case.normal] if sign.startswith(n)), None)
        if name is None:
            continue
        mentioned.add(name)
        observed = seen.get(name, "normal")
        if observed in sign:
            score += 1 if observed == "normal" else 2
            agree.append(sign)
        elif observed != "normal" and "normal" not in sign:
            score -= 3
            against.append(f"{name} {observed}, but the manual expects the opposite")
        elif "slightly" in sign:
            score -= 0.5  # may simply be too small to see
        elif observed == "normal":
            score -= 1.5
            against.append(f"{name} is still normal")
        else:
            score -= 2
            against.append(f"{name} {observed}, but should stay normal")
    for name in seen.keys() - mentioned:
        score -= 1
        against.append(f"{name} {seen[name]}, which the manual does not mention")
    return score, agree, against


class OfflineDiagnoser:
    name = "offline-rules"

    def diagnose(
        self, case: Case, sections: list[Section], feedback: list[str]
    ) -> tuple[Diagnosis, Usage]:
        ranked = sorted(
            ((*_compare(case, section), section) for section in sections if section.is_fault),
            key=lambda item: -item[0],
        )
        usage = Usage(self.name)
        if not ranked or ranked[0][0] <= 0:
            names = " and ".join(symptom["name"].lower() for symptom in case.symptoms)
            return (
                Diagnosis(
                    fault=None,
                    summary=f"The change in {names} does not fit any fault in the manual. "
                    "Inspect the machine and check the sensors first.",
                    confidence="low",
                    evidence=[],
                    ruled_out=[],
                    steps=["Check the sensors and their cables", "Inspect the machine"],
                    parts=[],
                    skills=["mechanical"],
                    hours=1,
                    stop_machine=False,
                ),
                usage,
            )
        score, agree, _, best = ranked[0]
        margin = score - (ranked[1][0] if len(ranked) > 1 else 0)
        complete = len(agree) == len(best.items("Signs"))
        confidence = "high" if complete and margin >= 2 else "medium" if margin >= 1 else "low"
        moved = " and ".join(
            f"{item['name'].lower()} {item['direction']}" for item in case.symptoms
        )
        summary = f"Most likely cause: {best.title.lower()}. {moved[0].upper()}{moved[1:]}"
        summary += (
            ", exactly as the manual describes."
            if complete
            else ", which fits this fault better than any other in the manual."
        )
        return (
            Diagnosis(
                fault=best.id,
                summary=summary,
                confidence=confidence,
                evidence=[Evidence(section=best.id, quote=sign) for sign in agree],
                ruled_out=[
                    RuledOut(section=section.id, reason=against[0])
                    for _, _, against, section in ranked[1:3]
                    if against
                ],
                steps=best.items("Steps"),
                parts=[part for part in best.value("Parts").split(", ") if part],
                skills=best.value("Skills").split(", "),
                hours=float(best.value("Time").split()[0]),
                stop_machine=best.value("Stop the machine") == "yes",
            ),
            usage,
        )
