"""Round the two heights of the grid renderer's gray ridge tile."""

from compile_relay import PAGE, checksum
from load91 import OFFSET
from walls91 import pack
from finish116 import pattern

# The same phase can occur in consecutive rows. Keep a continuous body
# of midtone ink and limit the shoulder and shadow to a few edge pixels.
CREST = "22211111 21111111 11111111 11111111 11111111 11111111 11111111 11111111"
SLOPE = "11111111 11111111 11111111 11111111 11111111 11111111 11111111 11111112"


def patch(rom):
    """Use two slots freed by the wall fitter. The camera and yaw table stay intact."""
    data = bytearray(rom)
    for index, page, pal, mask in ((264, 0x4D, 2, CREST), (265, 0x4C, 2, SLOPE)):
        start = OFFSET + (index - 240) * 16
        data[start : start + 16] = pack(pattern(mask).reshape(1, 8, 8))
        pos = 117 * PAGE + page * 256 + 34 * 2
        assert data[pos : pos + 2] == bytes((134, 2))
        data[pos : pos + 2] = bytes((index - 240 + 227, 8 | pal))
    return checksum(data)
