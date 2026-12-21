# Independent front-plane-cull validation

Diagnostic ROM `build/optimization-lab/round3/front-cull/linked/diagnostic.gbc`, SHA-256 `277dddf0607cc207aad5d49444525c263b133c93f6b3ade35ab9868233453f9b`, was compared with official v52 `a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea` without production edits.

The complete 636 native portal-midpoint/cardinal survey preserves all outcomes: 632 successful source draws and the same four bounded fallbacks. Every successful source canvas hash, camera eye, independent-reference sample population and disagreement record matches v52 exactly. Raw and comparison receipts are in `build/optimization-lab/round3/front-cull/validation/boundary.json` and `boundary-compare.json`. This sweep compares source canvases; it does not independently compare every LCD pixel or every depth value. Root separately tested nine complete native canvases/depths/LCDs.

Moving supporting-plane rejection ahead of vertex projection is not a universal per-camera improvement. The sampled complete-draw interval improves 4.25% on average over successful boundary cases, with results ranging from a 19.63% regression to a 25.20% reduction. The old order can cheaply reject both endpoints behind the camera before doing plane work; the new order pays that plane work first. These are instrumented single-draw intervals with native IRQs, not frame rates or per-frame equal-work predictions.

Four actual native 900-LCD-refresh basic-room routes were measured with sound enabled, real right/left input, geometry mode, the native FIFO protocol and 900-refresh readiness. The original collision/gameplay maps and actor setup remain unchanged. Every route remains in PLAY and has no FIFO overflow.

|Room / input|v52 published FPS|Candidate published FPS|v52 changed-LCD FPS|Candidate changed-LCD FPS|World hold, before → after|
|---|---:|---:|---:|---:|---:|
|hangar69 / right|16.06|16.39|11.88|12.08|9 → 8|
|hangar69 / left|16.26|16.46|11.88|12.21|8 → 8|
|hangar0 / right|13.34|13.54|11.15|11.41|35 → 31|
|hangar0 / left|13.54|13.87|10.09|10.15|35 → 31|

Raw native history and comparison: `build/optimization-lab/round3/front-cull/validation/basic.json` and `basic-compare.json`. Each route is one bounded run, compared with the retained v52 run under the same harness/configuration; these are not repeated confidence intervals. This remains well short of the requested 30+ basic-room FPS.
