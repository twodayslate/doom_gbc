"""Keep adjacent sectors live across ceiling changes in the grid projector."""

import build124
from compile_relay import PAGE
from rgb102 import assemble

BASE = 114 * PAGE


def apply(data):
    code, labels = assemble(__file__)
    old = build124.TARGET.read_bytes()
    for name in ("Route", "Height", "Door", "Active"):
        a, b = labels[name], labels[name + "End"]
        region = slice(BASE + a, BASE + b)
        assert old[region] == data[region]
        data[region] = code[a:b]
