"""Reuse the six-route v92 measurement with each stage of the new pipeline."""

from unittest.mock import patch

import bench93
import speed92


def versions():
    yield "before", bench93.BEFORE.read_bytes()
    for tag in ("projection", "crossings", "prefix", "writer", "unpruned", "both"):
        yield tag, (bench93.OUT / f"{tag}.gbc").read_bytes()


if __name__ == "__main__":
    with bench93.settings(), patch.object(speed92, "versions", versions):
        speed92.run()
