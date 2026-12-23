"""Build JEV Choice content, send once with the supplied client and credentials,
and validate the returned score. No quiz, secret or learner state lookup."""
import json

MODEL = "jev-1.14.0"
BASE_URL = "https://api.typesafe.ai/v1"


def select_rubric(spec, component):
    if component not in spec["components"]:
        raise ValueError(f"Unknown component: {component}")
    return spec["components"][component]


def build_content(record, spec):
    rubric = select_rubric(spec, record["component_id"])
    # Never serialize the whole record: even accidental master rows cannot leak labels.
    state = json.dumps({key: record[key] for key in
                        ("story", "assessment_question", "child_answer")}, ensure_ascii=False)
    instructions = {
        "skill": spec["skill"], "age": spec["age"],
        "evaluator_task": spec["evaluator_task"], "general_rules": spec["general_rules"],
        "special_cases": spec["special_cases"],
        "selected_component": record["component_id"] + " — " + rubric["name"],
        "assessment_objective": rubric["assessment_objective"],
        "observable_indicator": rubric["observable_indicator"],
        "decision_rules": rubric["decision_rules"],
    }
    if "important" in rubric:
        instructions["important"] = rubric["important"]
    return {"state": state, "instructions": json.dumps(instructions, ensure_ascii=False, indent=2),
            "scoring_levels": {k: v["title"] + "\n" + v["definition"]
                               for k, v in rubric["scoring_levels"].items()}}


def build_request(content):
    return {
        "model": MODEL,
        "state": content["state"],
        "questions": {"assessment_score": {
            "type": "choice",
            "instructions": content["instructions"],
            "criteria": {f"score_{k}": v for k, v in content["scoring_levels"].items()},
        }},
    }


def request(client, key, body):
    return client.post(BASE_URL + "/systemone", json=body,
                       headers={"Authorization": f"Bearer {key}"})


def parse_response(data):
    answer = data["answers"]["assessment_score"]
    if answer.get("type") != "choice":
        raise ValueError("Expected a Choice answer")
    choice = answer["choice"]
    if choice not in ("score_0", "score_1", "score_2"):
        raise ValueError("Invalid Choice option")
    return {"predicted_score": int(choice[-1]),
            "probabilities": json.dumps(answer.get("probabilities")),
            "confidence": answer.get("confidence")}
