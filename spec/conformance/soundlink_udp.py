#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Run independent wire codecs against checked-in fixtures; no SDK/network."""
import argparse
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
HEADER = struct.Struct("<8sIIQQB7sd")
LANE = struct.Struct("<hH8f3f")

def decode(data):
    if len(data) != 336:
        return None
    magic, version, size, seq, ns, playing, pad, beat = HEADER.unpack_from(data)
    if (magic, version, size) != (b"GORGLNK2", 1, 336) or playing not in (0, 1) or pad != bytes(7):
        return None
    if not math.isfinite(beat) or beat < 0:
        return None
    lanes = []
    for i in range(6):
        offset = 48 + i * 48
        lane = LANE.unpack_from(data, offset)
        machine, mask, *values = lane
        if not -1 <= machine <= 191 or mask > 255:
            return None
        for j, x in enumerate(values[:8]):
            if mask & (1 << j):
                if not 0 <= x <= 1:
                    return None
            elif data[offset + 4 + j*4:offset + 8 + j*4] != bytes(4):
                return None
        gate, velocity, pitch = values[8:]
        if gate not in (0, 10) or not 0 <= velocity <= 10 or not math.isfinite(pitch):
            return None
        lanes.append(lane)
    return seq, ns, playing, beat, lanes

def encode(snapshot):
    seq, ns, playing, beat, lanes = snapshot
    return HEADER.pack(b"GORGLNK2", 1, 336, seq, ns, playing, bytes(7), beat) + b"".join(
        LANE.pack(*lane) for lane in lanes
    )

def newer(previous, incoming):
    return 0 < (incoming - previous) % (1 << 64) < (1 << 63)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-only", action="store_true", help="Explicitly skip compiled checks")
    args = parser.parse_args()
    cases = [line.split() for line in (HERE.parent / "fixtures/soundlink-udp-v1.txt").read_text().splitlines()
             if line and not line.startswith("#")]
    assert len({name for name, _, _ in cases}) == len(cases)
    assert HEADER.size == LANE.size == 48
    expected = []
    for name, verdict, wire in cases:
        data = b"" if wire == "-" else bytes.fromhex(wire)
        decoded = decode(data)
        assert (decoded is not None) == (verdict == "accept"), name
        if decoded is not None:
            assert encode(decoded) == data, name
        expected.append(wire if verdict == "accept" else "reject")
        if name == "active":
            seq, ns, playing, beat, lanes = decoded
            assert (seq, ns, playing, beat) == (0x0102030405060708, 0x1112131415161718, 1, 12.75)
            for i, lane in enumerate(lanes):
                machine, mask, *values = lane
                assert machine == (-1 if i == 0 else 191 if i == 5 else i*7)
                assert mask == (1 << i) | 128
                assert values[7] == 1 and values[i] == (0 if i == 0 else (i+1)/8)
                assert values[8:] == [10 if i % 2 == 0 else 0, i*2, (i-2)*0.5]
            assert math.copysign(1, lanes[0][2]) == -1
        if name == "legacy-v2":
            assert data[:8] == struct.pack("<Q", 0x474f5247534e4431)
            assert struct.unpack_from("<II", data, 8) == (2, 336)
    assert newer(7, 8) and newer((1 << 64)-1, 0)
    assert not newer(7, 7) and not newer(7, 6) and not newer(0, 1 << 63)
    print(f"Python: {len(cases)} cases passed; sequence wrap/duplicate boundaries passed")
    if args.python_only:
        print("C++ and Rust explicitly skipped")
        return
    trace = "\n".join(wire for _, _, wire in cases) + "\n"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        suffix = ".exe" if os.name == "nt" else ""
        cpp = tmp / ("cpp" + suffix)
        rust = tmp / ("rust" + suffix)
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                        str(HERE / "soundlink_udp.cpp"), "-o", str(cpp)], check=True)
        subprocess.run(["rustc", "--edition=2021", "-D", "warnings", "-O", str(HERE / "soundlink_udp.rs"),
                        "-o", str(rust)], check=True)
        for label, exe in (("C++17", cpp), ("Rust", rust)):
            output = subprocess.check_output([str(exe)], input=trace, text=True).splitlines()
            assert len(output) == len(expected), (label, len(output))
            for (name, _, _), got, want in zip(cases, output, expected):
                assert got == want, (label, name, got, want)
            print(f"{label}: {len(cases)} cases passed; accepted bytes match exactly")

if __name__ == "__main__":
    main()
