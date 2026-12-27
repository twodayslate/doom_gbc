"""Compare the same stage boundaries on both v125 and v126."""

from unittest.mock import patch

import build125
import profile125
from build126 import OUT, PIN, TARGET
from profile125 import sample


def run():
    # The added LD C,A shifts the ray jump by one byte.
    with patch.multiple(
        profile125,
        OUT=OUT,
        PIN=PIN,
        TARGET=TARGET,
        build124=build125,
        sample=lambda rom, after: sample(rom, True, ray_pc=0x40CE if after else 0x40CD),
    ):
        profile125.run()


if __name__ == "__main__":
    run()
