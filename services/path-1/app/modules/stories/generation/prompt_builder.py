import re


class PromptBuilder:

    PLACEHOLDER = re.compile(
        r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}"
    )

    def render(self, template: str, variables: dict) -> str:

        required = set(self.PLACEHOLDER.findall(template))

        missing = required - variables.keys()

        if missing:
            raise ValueError(
                f"Missing prompt variables: {sorted(missing)}"
            )

        for key in required:
            if not isinstance(variables[key], str) or not variables[key].strip():
                raise ValueError(f"Invalid prompt variable: {key}")

        return self.PLACEHOLDER.sub(
            lambda match: variables[match.group(1)],
            template
        )

    def prepare_variables(
        self,
        case: dict,
        config: dict,
        chunks: list[str],
        selection: dict,
    ) -> dict:
        query = case["query"]
        if query["skill_id"] != config["skill_id"]:
            raise ValueError("Skill configuration does not match context.")
        if len(chunks) != 3:
            raise ValueError("Expected exactly three formatted chunks.")

        component = config["components"][query["component_id"]]
        for key in ("learning_objective", "assessment_objective"):
            if not isinstance(component.get(key), str) or not component[key].strip():
                raise ValueError(f"Invalid educational objective: {key}")

        variables = {key: query[key] for key in (
            "skill_id", "skill_name", "component_id", "component_name", "difficulty_level"
        )}
        variables["skill_definition"] = config["skill_definition"]
        for key in ("learning_objective", "assessment_objective", "component_requirements",
                    "observable_indicator", "rubric_score_0", "rubric_score_1", "rubric_score_2"):
            variables[key] = component[key]
        variables.update(config["difficulty_levels"][query["difficulty_level"]])
        variables.update({f"chunk_{i}": chunk for i, chunk in enumerate(chunks, 1)})
        for key in ("difficulty_examples", "character_1", "character_2",
                    "teaching_scenario", "challenge_scenario"):
            if key not in selection:
                raise ValueError(f"Missing selection field: {key}")
            variables[key] = selection[key]
        return variables


def format_examples(examples: list[dict]) -> str:
    return "\n\n---\n\n".join(
        format_example(number, example)
        for number, example in enumerate(examples, start=1)
    )

def format_example(number: int, example: dict) -> str:
    return "\n".join(
        [
            f"Example {number}",
            "",
            f"Difficulty: {example['difficulty_level']}",
            "",
            "Story:",
            example["reference_story"],
            "",
            "Question:",
            example["reference_assessment_question"],
        ]
    )
