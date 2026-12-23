"""Verify all prompt budgets offline. Optional local generation with synthetic scores."""
import argparse
import random

from app.modules.progress import adaptive
from app.modules.stories.generation.service import StoryGenerator, budget, local_client
from app.modules.stories.generation.model_config import MODEL, OPTIONS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", choices=("SK1", "SK2"))
    args = parser.parse_args()
    generator = StoryGenerator(None, sampler=random.Random(42))
    totals = []
    for skill, component, level in generator.cases:
        activity = adaptive.Activity("check", "synthetic", skill, component, None, level)
        plan = generator._assemble(activity, generator.characters[:2], generator.scenarios[:2])
        totals.append(budget(plan.prompt, MODEL, OPTIONS)["reserved_total_tokens"])
    print(f"{len(totals)} cases checked. Max reserved tokens: {max(totals)}/{OPTIONS['num_ctx']}")
    if args.generate:
        state = adaptive.start("synthetic", args.generate)
        for score in (0, 2, 1, 2, 2, 1):
            state = adaptive.apply(state, state.pending, adaptive.Result("SCORED", score))
        generator.client = local_client()
        story = generator.generate(state)
        print(story.model, story.activity.skill, story.activity.component, story.activity.assigned)
        print(story.story)
        print(story.question)


if __name__ == "__main__":
    main()
