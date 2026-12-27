"""Assemble a sibling RGBDS source file and retain native ROMX addresses."""

from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess


def assemble(module):
    with TemporaryDirectory() as tmp:
        src = Path(module).with_suffix(".asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", src], check=True, cwd=tmp)
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], check=True, cwd=tmp
        )
        lab = {}
        for line in Path(tmp, "a.sym").read_text().splitlines():
            if line.startswith("01:"):
                addr, label = line.split()
                lab[label] = int(addr[3:], 16)
        return Path(tmp, "a.bin").read_bytes(), lab
