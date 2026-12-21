"""Bind final v50 evidence, assert unchanged outputs, and summarize measured gains.

Run with the plugin PyBoy Python environment (NumPy required) from Cartridge.
This reads existing native observations; it does not replace their collection.
"""
from pathlib import Path
import hashlib
import json

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "build/optimization-lab"


def read(path):
    return json.loads((ROOT / path).read_text())


def main():
    rom = ROOT / "build/doom-source-tables-v50.gbc"
    sha = hashlib.sha256(rom.read_bytes()).hexdigest()
    assert sha == "d6f01a97d5e90868b619b0d4f40ebaabb6b89f35cf5e54471e5346ed5d4fc286"
    before = read("build/optimization-lab/baseline/report.json")
    after = read("build/optimization-lab/final-measure/report.json")
    assert after["sha256"] == sha
    fixed = []
    baseline = {r["name"]: r for r in before["records"]}
    assert len(after["records"]) == len(baseline) == 9
    for r in after["records"]:
        name = r["name"]
        a = np.load(LAB / "baseline" / (name + ".npz"))
        b = np.load(LAB / "final-measure" / (name + ".npz"))
        differences = {k: int(np.count_nonzero(a[k] != b[k])) for k in a.files}
        assert set(a.files) == set(b.files) == {"pixels", "canvas", "depth"}
        assert not any(differences.values()), (name, differences)
        assert r["source"] == r["pack"] == len(r["costs"]) == 5
        assert r["fallback"] == 0
        old = baseline[name]["median_cycles"]
        new = r["median_cycles"]
        fixed.append(dict(scene=name, before_cycles=old, after_cycles=new,
                          cycle_reduction_percent=100 * (old-new)/old,
                          differences=differences))

    old_basic = read("build/source-bsp/basic-v49.json")
    basic = read("build/optimization-lab/basic-v50.json")
    assert basic["rom_sha256"] == sha
    old_routes = {(r["scene"], r["route"]): r for r in old_basic["records"]}
    actual = []
    for r in basic["records"]:
        old = old_routes[r["scene"], r["route"]]
        assert r["refreshes"] == old["refreshes"] == 900
        assert r["remained_in_play"] and r["status"] == "measured"
        assert r["queue_final"]["overflow"] == 0
        actual.append(dict(scene=r["scene"], route=r["route"],
                           before_visible_fps=old["changed_lcd_fps"],
                           after_visible_fps=r["changed_lcd_fps"],
                           after_world_publication_fps=r["world_fps"],
                           queue_high_water=r["queue_high_water"],
                           longest_world_hold_refreshes=r["longest_world_hold_refreshes"]))
    assert len(actual) == 4

    oracle = read("build/optimization-lab/oracle-v50/report.json")
    assert oracle["rom_sha256"] == sha
    failure_fields = ["ink_failures", "structural_failures", "depth_failures",
                      "canvas_publication_mismatches", "canvas_core_mismatches"]
    for r in oracle["cases"]:
        assert not any(r[k] for k in failure_fields)
    oracle_counts = dict(fixtures=len(oracle["cases"]),
                         strict_core_checks=sum(r["core"] for r in oracle["cases"]),
                         eligible_depth_checks=sum(r["counts"]["depth_checked"] for r in oracle["cases"]),
                         canvas_band_publications=560 * len(oracle["cases"]),
                         failures=0, limitations=oracle["limitations"])

    missions = read("build/optimization-lab/mission-start-v50/report.json")
    assert missions["sha256"] == sha and len(missions["cases"]) == 18
    unaffected = [r for r in missions["cases"] if not r["intended_geometry_change"]]
    for r in unaffected:
        assert not any(r[k] for k in ["baseline_rgb112_difference",
                                     "baseline_rgb144_difference", "baseline_depth_difference"])
    assert len(unaffected) == 17

    compiler = read("build/optimization-lab/compiler-v50.json")
    linked = read("build/optimization-lab/linked-v50.json")
    assert compiler["success"] and compiler["rom_sha256"] == sha
    assert linked["pass_"] and linked["rom"]["sha256"] == sha

    pcm = read("build/optimization-lab/pcm-v50.json")
    assert pcm["sha256"] == sha and len(pcm["records"]) == 6
    for r in pcm["records"]:
        assert r["draws"] == 4 and r["source_returns"] == [1]*4
        assert r["pcm_stress"] and r["pcm_voices"] == 3
        assert r["pcm_extended_samples"] > 0 and not r["protected_memory_failures"]
    min_sp = min(r["pcm_min_SP"] for r in pcm["records"])
    assert min_sp > 0xcecb

    freeze = read("build/optimization-lab/final-prebuild.json")
    manifest_paths = {r["path"] for r in freeze["files"]}
    for r in freeze["files"]:
        p = ROOT / r["path"]
        assert p.stat().st_size == r["bytes"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == r["sha256"], r["path"]
    current_paths = {str(p.relative_to(ROOT)) for folder in ["assets", "plugins", "tools", "tests"]
                     for p in (ROOT / folder).rglob("*") if p.is_file()
                     and "__pycache__" not in p.parts and p.suffix != ".pyc"}
    assert current_paths == manifest_paths, (current_paths-manifest_paths, manifest_paths-current_paths)

    performance = read("build/optimization-lab/performance-v50.json")["after"]
    assert performance["sha256"] == sha
    result = dict(
        rom=str(rom.relative_to(ROOT)), sha256=sha,
        scope="Hangar actor-free source-BSP geometry diagnostic; normal gameplay and other maps retain their renderer",
        native_source_manifest=dict(path="build/optimization-lab/final-prebuild.json",
                                    original_tree_identifier=freeze["tree_sha256"],
                                    files_verified=len(freeze["files"]), changed_files=0, unexpected_files=0),
        timing_boundary="draw_performance entry through finish_frame entry; excludes finish_frame body/publication",
        fixed_pose_comparisons=fixed, actual_basic_room_turns=actual,
        other_actual_trials=performance["trials"], oracle=oracle_counts,
        compiler_tests=compiler["tests"], linked_tests=linked["tests_run"],
        original_wad_records_checked=linked["records"], independent_tree_walks=linked["point_walks"],
        unaffected_mission_starts=len(unaffected),
        pcm=dict(scenes=6, draws=24, voices=3, protected_memory_failures=0,
                 sampled_min_sp=hex(min_sp), bytes_above_protected_end=min_sp-0xcecb,
                 limitation="Bounded interrupt/stack observations, not a perceptual audio-quality or exhaustive safety claim"),
        target_30fps_met=False,
        remaining_issues=["Walking armor-landing trial has one conservative fallback and 0.83 visible FPS",
                          "Input delay remains; normal textured gameplay has not adopted this renderer",
                          "Masked two-sided middle surfaces absent from structural diagnostic",
                          "Browser preview preserved on old ROM because recording closure acknowledgement is unresolved"],
        evidence=dict(public_native_play="build/optimization-lab/public-play-v50.json",
                      official_build="build/optimization-lab/official-build-v50.json"))
    (LAB / "final-results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(rom_sha256=sha, fixed_views=len(fixed),
                          cycle_reduction_range=[min(r["cycle_reduction_percent"] for r in fixed),
                                                 max(r["cycle_reduction_percent"] for r in fixed)],
                          visible_fps_range=[min(r["after_visible_fps"] for r in actual),
                                             max(r["after_visible_fps"] for r in actual)],
                          oracle=oracle_counts, pcm=result["pcm"],
                          source_files_verified=len(freeze["files"])), indent=2))


if __name__ == "__main__":
    main()
