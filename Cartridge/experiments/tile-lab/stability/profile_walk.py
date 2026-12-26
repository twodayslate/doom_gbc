"""Profile live control routes separately from uninstrumented timing."""

from profile_combat import Profile
from evaluate import rom, save
from measure90 import camera, measure, shots, VIEW_SHARED
from trial import route


def profile(path=None):
    path = path or rom("fixed")
    data = path.read_bytes()
    for name, idx, keys in [
        ("early", None, ["up"]),
        ("climb", 1, ["up"]),
        ("turn", None, ["right"]),
        ("zigzag", 3, ["right"]),
        ("fight", 6, ["right", "a"]),
    ]:
        c = camera(data)
        try:
            x, y, a = 1856, 1616, 192
            if idx is not None:
                x, y, a = [s for s in shots()[0] if s.background][idx].camera[:3]
                x, y = x - c.m.ox, c.m.oy - y
            gb = c.view(x, y, a, VIEW_SHARED)
            sample = Profile(gb, path)
            expected, _ = route(data, name, keys, False)
            row = measure(gb, keys, expected["frames"])
            assert row == expected, (name, row, expected)
            cost = sample.summary()
            print(name, [(k, v["pct"]) for k, v in list(cost.items())[:9]])
            for func, totals in cost.items():
                if totals["pct"] >= 0.5:
                    yield dict(route=name, function=func, **totals)
        finally:
            c.gb.stop(save=False)


if __name__ == "__main__":
    save("profile", list(profile()))
