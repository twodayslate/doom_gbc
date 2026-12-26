"""Replay actual gameplay render requests on a cold v93 grid, including shutters."""

from collections import Counter
from hashlib import sha256
from unittest.mock import patch

import bench93
import bench94
from command_history import symbols_for
import expand
from measure90 import camera
from precompute import BASE
import verify_motion


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions for gameplay comparisons")
    counts = Counter()

    def grid_camera(rom):
        c = camera(rom)
        c.gb.memory[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        return c

    def measured_camera(rom):
        c = grid_camera(rom)

        def record(tag):
            counts[tag] += 1

        # These counters include the camera's setup draws and can include
        # a final unfinished render. Only completed draws are compared.
        c.gb.hook_register(115, 0x4098, record, "grid")
        c.gb.hook_register(115, 0x4527, record, "active_upper")
        return c

    # Same dispatch point as replay_relay.Renderer, before both cache probes.
    syms = symbols_for(BASE).copy()
    syms["_render_source_bsp"] = 0xEA7B54
    rows = []
    path = bench94.OUT / "both.gbc"
    with (
        bench94.settings(),
        patch.object(verify_motion, "symbols_for", return_value=syms),
        patch.object(verify_motion, "camera", grid_camera),
    ):
        ref = verify_motion.Reference(bench94.BEFORE, BASE)
        try:
            for route in verify_motion.ROUTES:
                counts.clear()
                with patch.object(verify_motion, "camera", measured_camera):
                    draws = verify_motion.capture(path, route, BASE)
                for i, (scene, out, _) in enumerate(draws):
                    expected = ref.read(scene)
                    for field, a, b in zip(
                        ("depth", "tiles", "attributes", "lighting"),
                        out,
                        expected,
                        strict=True,
                    ):
                        assert a == b, (route, i, field)
                heights = len({scene.sectors[33] for scene, _, _ in draws})
                active = sum(scene.door == 4 for scene, _, _ in draws)
                print(route, len(draws), counts, heights, active, flush=True)
                assert counts["grid"] >= len(draws)
                if route == "door":
                    assert heights > 1 and active and counts["active_upper"]
                rows.append(
                    dict(
                        route=route,
                        matched=len(draws),
                        stationary_ray_cache_enabled=sum(
                            bool(flag) for _, _, flag in draws
                        ),
                        door_heights=heights,
                        active_door_draws=active,
                        active_upper_calls=counts["active_upper"],
                        sha256=sha256(path.read_bytes()).hexdigest(),
                    )
                )
        finally:
            ref.c.gb.stop(save=False)
        with bench93.experiment():
            bench93.grid.save("live", rows)


if __name__ == "__main__":
    run()
