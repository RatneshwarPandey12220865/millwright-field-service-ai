import re

import pytest

from app.catalog import SKILLS, TYPES
from app.library import get_section, search, sections


@pytest.mark.parametrize("model", TYPES)
def test_every_fault_has_a_complete_section(model):
    keys = {section.key for section in sections(model)}
    assert {"overview", "normal-values", "safety", "maintenance"} <= keys
    for fault in TYPES[model].faults:
        section = get_section(f"{model}#{fault}")
        assert section.is_fault
        assert len(section.items("Signs")) >= 3
        assert len(section.items("Steps")) >= 4
        assert set(section.value("Skills").split(", ")) <= set(SKILLS)
        assert float(section.value("Time").split()[0]) > 0
        assert section.value("Stop the machine") in ("yes", "no")


@pytest.mark.parametrize("model", TYPES)
def test_alarm_limits_agree_with_the_manual(model):
    table = get_section(f"{model}#normal-values").text
    for channel in TYPES[model].channels:
        if channel.kind == "load":
            continue
        row = next(line for line in table.splitlines() if line.startswith(f"| {channel.name} |"))
        limits = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", row.split("|")[3])}
        assert limits == {limit for limit in (channel.low, channel.high) if limit is not None}


@pytest.mark.parametrize("model", TYPES)
def test_described_signs_match_what_the_simulator_does(model):
    """The simulator and the manual are written separately, so keep them honest."""
    for fault, effects in TYPES[model].faults.items():
        for sign in get_section(f"{model}#{fault}").items("Signs"):
            channel = next(c for c in TYPES[model].channels if sign.startswith(c.name))
            effect = effects.get(channel.kind, 0)
            expected = "rises" if effect > 0 else "falls" if effect < 0 else "normal"
            assert expected in sign, f"{fault}: {sign}"


def test_search_finds_the_section_a_technician_means():
    hits = search("crackling noise like gravel, pressure drops")
    assert hits[0][0].id == "cp40#cavitation"
    assert search("oil stains and warm water", "wc300")[0][0].key == "refrigerant-leak"
    assert search("zzz") == []
