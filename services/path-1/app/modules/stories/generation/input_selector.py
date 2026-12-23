"""Select inputs without owning learner history or activity reservations."""


def select_characters(characters, sampler):
    return tuple(sampler.sample(characters, 2))


def select_scenarios(scenarios, offset):
    index = 2 * offset % len(scenarios)
    return scenarios[index], scenarios[(index + 1) % len(scenarios)]


def select_examples(examples, key):
    fields = ("skill_id", "component_id", "difficulty_level")
    selected = [e for e in examples if tuple(e[k] for k in fields) == key]
    if len(selected) != 4:
        raise ValueError(f"Invalid examples for {key}")
    return selected
