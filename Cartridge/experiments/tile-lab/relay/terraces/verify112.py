"""Check v112 clipping and actual moving backgrounds independently of frame pacing."""

from unittest.mock import patch

import verify110
import verify111
from bench112 import BEFORE, OUT, PIN, check_layout


def main():
    with patch.multiple(
        verify110, BEFORE=BEFORE, OUT=OUT, PIN=PIN, check_layout=check_layout
    ):
        verify110.main()
    # Both versions can interrupt a column pass to present a previous page.
    with patch.multiple(verify111, BEFORE=BEFORE, OUT=OUT, check_layout=check_layout):
        verify111.main(prior_overlap=True)


if __name__ == "__main__":
    main()
