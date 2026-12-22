"""Synthetic SK2 journey for tests only."""
from app.modules.progress.adaptive import start, apply, Result


def journey():
    state = start("demo", "SK2")
    initial = [0, 2, 1, 2, 2, 1]
    dropped = False
    while not state.complete:
        if state.step >= 100:
            raise RuntimeError("Simulation did not finish")
        a = state.pending
        c = state.component(a.component)
        if state.in_quiz:
            score = initial[state.step]
        elif state.step == 8:  # cancel a pending promotion
            score = 0
        elif a.component == "C1" and c.advanced == 1 and not dropped:
            score, dropped = 0, True
        elif a.component == "C3" and not c.advanced:
            score = 0  # qualifies despite zero because ChEv remains above 1.5
        else:
            score = 2
        after = apply(state, a, Result("SCORED", score))
        yield state, score, after
        state = after
