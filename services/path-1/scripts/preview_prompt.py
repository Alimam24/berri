"""Preview a synthetic story prompt locally without creating a model client."""
import argparse

from app.modules.progress.adaptive import Activity, LEVELS
from app.modules.stories.generation.service import StoryGenerator
from app.modules.stories.generation.input_selector import select_characters, select_scenarios
from app.modules.stories.generation.model_config import MODEL, OPTIONS


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", required=True, choices=("SK1", "SK2"))
    parser.add_argument("--component", required=True, choices=("C1", "C2", "C3"))
    parser.add_argument("--level", required=True, choices=LEVELS)
    args = parser.parse_args(argv)

    generator = StoryGenerator(None)
    activity = Activity("preview", "synthetic", args.skill, args.component, None, args.level)
    plan = generator._assemble(
        activity,
        select_characters(generator.characters, generator.sampler),
        select_scenarios(generator.scenarios, 0),
    )

    from app.modules.stories.generation.token_budget import MissingTokenizerFiles, validate_context_budget
    try:
        tokens = validate_context_budget(plan.prompt, MODEL, OPTIONS.copy())["preflight_prompt_tokens"]
    except MissingTokenizerFiles:
        tokens = "unavailable (local tokenizer files missing)"

    v = plan.variables
    print("STORY GENERATION - PROMPT PREVIEW")
    print(f"Skill: {args.skill}\nComponent: {args.component}\nDifficulty: {args.level}")
    print(f"Model: {MODEL}")
    print(f"Character 1: {v['character_1']}\nCharacter 2: {v['character_2']}")
    print(f"Teaching Scenario: {v['teaching_scenario']}")
    print(f"Challenge Scenario: {v['challenge_scenario']}")
    print("Reference Examples:", ", ".join(plan.examples))
    print("Scientific Chunks:", ", ".join(plan.chunks))
    print(f"Prompt Variables: {len(v)}\nPrompt Tokens: {tokens}")
    print("FINAL PROMPT")
    print(plan.prompt)
    print("END OF PROMPT")


if __name__ == "__main__":
    main()
