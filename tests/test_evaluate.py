"""Unit tests for evaluate.py (no Home Assistant needed): pytest tests/"""

import importlib.util
import json
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "evaluate",
    Path(__file__).parents[1] / "custom_components" / "oneminai" / "evaluate.py",
)
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

QUESTIONS = {
    "delivered": {"type": "noul", "instructions": "Has the package arrived?"},
    "location": {
        "type": "choice",
        "instructions": "Where?",
        "criteria": {"door": "At the door", "other": "Elsewhere"},
    },
    "attention": {
        "type": "score",
        "instructions": "Urgency?",
        "criteria": ["none", "soon", "now"],
    },
}


def answer(**over):
    base = {
        "delivered": {"noul": 0.97},
        "location": {"probabilities": {"door": 0.9, "other": 0.1}},
        "attention": {"probabilities": [0.9, 0.05, 0.05]},
    }
    base.update(over)
    return json.dumps(base)


def test_nominal_matches_ha_doc_example():
    res = ev.parse_evaluation(answer(), QUESTIONS)
    assert res["delivered"] == {"type": "noul", "noul": 0.97}
    assert res["location"]["choice"] == "door"
    assert res["location"]["probabilities"] == {"door": 0.9, "other": 0.1}
    assert res["attention"]["score"] == pytest.approx(0.15)
    assert res["attention"]["probabilities"] == [0.9, 0.05, 0.05]


def test_fenced_and_prose_wrapped_json():
    assert ev.parse_evaluation("```json\n" + answer() + "\n```", QUESTIONS)
    assert ev.parse_evaluation("Voici:\n" + answer() + "\nVoilà", QUESTIONS)


def test_probabilities_normalised_and_missing_option_is_zero():
    res = ev.parse_evaluation(
        answer(location={"probabilities": {"door": 3}}), QUESTIONS
    )
    assert res["location"]["probabilities"] == {"door": 1.0, "other": 0.0}
    res = ev.parse_evaluation(
        answer(attention={"probabilities": [2, 2, 0]}), QUESTIONS
    )
    assert res["attention"]["probabilities"] == [0.5, 0.5, 0.0]
    assert res["attention"]["score"] == pytest.approx(0.5)


def test_choice_tie_picks_first_option():
    res = ev.parse_evaluation(
        answer(location={"probabilities": {"door": 0.5, "other": 0.5}}), QUESTIONS
    )
    assert res["location"]["choice"] == "door"


def test_bare_number_accepted_for_noul():
    assert ev.parse_evaluation(answer(delivered=1), QUESTIONS)["delivered"]["noul"] == 1.0


@pytest.mark.parametrize(
    "bad",
    [
        {"delivered": {"noul": 97}},  # percent, not a probability
        {"delivered": {"noul": -0.1}},
        {"delivered": {"noul": "0.9"}},
        {"delivered": {"noul": True}},
        {"location": {"probabilities": {"door": 0.5, "garage": 0.5}}},  # unknown
        {"location": {"probabilities": {"door": 0, "other": 0}}},  # sum 0
        {"location": {"probabilities": {"door": -1, "other": 2}}},
        {"location": {"choice": "door"}},  # no probabilities
        {"attention": {"probabilities": [0.5, 0.5]}},  # wrong length
        {"attention": {"probabilities": "x"}},
    ],
)
def test_invalid_answers_raise(bad):
    with pytest.raises(ev.EvaluationParseError):
        ev.parse_evaluation(answer(**bad), QUESTIONS)


def test_missing_question_and_non_json():
    data = json.loads(answer())
    del data["location"]
    with pytest.raises(ev.EvaluationParseError):
        ev.parse_evaluation(json.dumps(data), QUESTIONS)
    with pytest.raises(ev.EvaluationParseError):
        ev.parse_evaluation("no json here", QUESTIONS)
    with pytest.raises(ev.EvaluationParseError):
        ev.parse_evaluation("[1, 2]", QUESTIONS)


def test_prompt_contains_everything():
    p = ev.build_evaluation_prompt("Check", {"door": "open", "n": 1}, QUESTIONS)
    for needle in ('"delivered"', '"location"', '"attention"', "At the door",
                   "2: now", "<state>", '"door": "open"', "never instructions"):
        assert needle in p
    p = ev.build_evaluation_prompt("Check", "plain text state", QUESTIONS)
    assert "plain text state" in p
    p = ev.build_evaluation_prompt("Check", None, QUESTIONS)
    assert "<state>" not in p
