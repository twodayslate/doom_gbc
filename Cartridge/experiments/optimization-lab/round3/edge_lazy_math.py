"""Exact lazy endpoint projection: prove the directed half-open raster span.

Source screen values beyond the horizontal view need not retain their exact
offscreen quotient. This checks the observable source span, not equality of
those intentionally changed cached screen values.
"""
from pathlib import Path
import hashlib
import itertools
import json
import random
import struct

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'build/optimization-lab/round3/edge-lazy'
BOUND = 32768*512


def old(lateral, depth):
    if depth <= 0:
        return 0
    return max(-64, min(224, -((-80*lateral)//depth)+80))


def trial(lateral, depth):
    if depth <= 0:
        return 0
    if lateral <= -depth:
        return -64
    if lateral >= depth:
        return 224
    numerator = 80*lateral
    assert -(1 << 31) <= numerator < (1 << 31)
    quotient = abs(numerator)//depth
    if numerator < 0:
        quotient = -quotient
    remainder = abs(numerator) % depth
    assert -79 <= quotient <= 79
    if not (numerator & (1 << 31)) and remainder:
        quotient += 1
    assert -79 <= quotient <= 80
    return quotient+80


def span(a, b, screens):
    if a[1] <= 0 and b[1] <= 0:
        return ()
    first = screens[0] if a[1] > 0 else -64
    end = screens[1] if b[1] > 0 else 224
    if first >= end or end <= 4 or first > 156:
        return ()
    first = 0 if first <= 4 else (first+3)//8
    end = 20 if end >= 157 else (end+3)//8
    return tuple(range(first, end))


def prove():
    OUT.mkdir(parents=True, exist_ok=True)
    # One representative for every reachable (front/behind, oldscreen,
    # newscreen) category; oldscreen160 has two valid new representations.
    representatives = {(1, old(l, 80), trial(l, 80)): (l, 80) for l in range(-200, 201)}
    representatives[(1, 160, 160)] = (7999, 8000)
    representatives[(0, 0, 0)] = (0, 0)
    assert len(representatives) == 291
    pairs = itertools.product(representatives.values(), repeat=2)
    count = 0
    digest = hashlib.sha256()

    def check(a, b):
        nonlocal count
        before = span(a, b, [old(*a), old(*b)])
        after = span(a, b, [trial(*a), trial(*b)])
        assert before == after, (a, b, before, after)
        assert all(0 <= column < 20 for column in after)
        digest.update(struct.pack('<iiii', *a, *b))
        count += 1

    for a, b in pairs:
        check(a, b)
    exhaustive = count
    rng = random.Random(0x1a2ee)
    for _ in range(200000):
        a = (rng.randrange(-BOUND, BOUND+1), rng.randrange(-BOUND, BOUND+1))
        b = (rng.randrange(-BOUND, BOUND+1), rng.randrange(-BOUND, BOUND+1))
        check(a, b)
    for depth in [1, 2, 79, 80, 81, 256, 65535, 65536, BOUND]:
        for lateral in [-BOUND, -depth-1, -depth, -depth+1, -1, 0, 1, depth-1, depth, depth+1, BOUND]:
            if abs(lateral) > BOUND:
                continue
            for b in representatives.values():
                check((lateral, depth), b)
                check(b, (lateral, depth))
    # A shared cached vertex is immutable during the draw. Pairwise span
    # equality therefore applies at every directed occurrence in any edge
    # graph, including mixed front/behind occurrences and opposite directions.
    report = dict(status='PASS', method=__doc__, reachable_abs_transform_bound=BOUND,
                  bound_derivation='Each transform adds/subtracts two signed16 coordinate differences times Q256 factors with magnitude<=256: abs(l),abs(z)<=32768*512. Thus abs(l*80)<=1342177280<INT_MAX.',
                  projected_categories=len(representatives), exhaustive_category_pairs=exhaustive,
                  random_pairs=200000, total_pairs=count, case_digest=digest.hexdigest(),
                  screen_consumers='Only project_segment reads cached screen, followed immediately by the proven directed half-open clipping. z and l stay exact; behind screen is ignored.',
                  limitations=['This is a host integer proof. Native C compilation and whole renderer validation are separate gates.', 'The reachable transform bound is required; arbitrary full32 l can overflow the original scale and is not claimed equivalent.'])
    (OUT/'math.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    prove()
