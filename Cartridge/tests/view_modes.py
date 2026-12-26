"""Expected title B / automap A quality order, starting at cold boot."""

SHARED = 9
TITLE_CYCLE = (SHARED, 7, 0, 3, 1, 2, 5)


def select_title_view(gb, target):
    """Reach a specific renderer with live input, including on older builds."""
    for _ in TITLE_CYCLE:
        if gb.memory[0xC2FF] == target:
            return
        gb.button("b", delay=9)
        gb.tick(51, True)
    raise AssertionError(("Unavailable title view", target, gb.memory[0xC2FF]))
