"""Keep the active aperture projector in the space reclaimed by sky indexing."""

from compile_relay import PAGE
from rgb102 import assemble
import motion121

SOURCE = 19 * PAGE
PROJECT = 114 * PAGE


def apply(data):
    code, labels = assemble(motion121.__file__)
    sink = code[labels["Sink"] : labels["SinkEnd"]]
    assert len(sink) == 69 and sink[:6] == bytes.fromhex("26d97ecd7345")
    source = SOURCE + labels["Sink"]
    assert data[source : source + len(sink)] == sink
    # $4fc0..d3 is the new column clipping table. Split the routine after
    # CALL, before any relative jumps, to keep both fragments clear of it.
    assert data[PROJECT + 0x4FC0 : PROJECT + 0x4FD4] == bytes(range(0x40, 0xE0, 8))
    data[PROJECT + 0x4FD4 : PROJECT + 0x4FDD] = sink[:6] + bytes.fromhex("c3804f")
    data[PROJECT + 0x4F80 : PROJECT + 0x4FBF] = sink[6:]
    # Install a three-byte branch instead of the whole program. D780 is
    # still refreshed per draw, including after a dispatch through live code.
    a = SOURCE + labels["Gate"] - 10
    assert data[a : a + 10] == bytes.fromhex("2163450645c5cd5345c1")
    data[a : a + 10] = bytes.fromhex("2163450603c5cd5345c1")
    data[source : source + 3] = bytes.fromhex("c3d44f")
