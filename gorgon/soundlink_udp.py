"""Loopback GORGLNK2 v1 receiver. No audio callback, Rack or HydraPy dependency."""
from __future__ import annotations
from dataclasses import dataclass
import argparse
import json
import math
import socket
import struct
import time

MAGIC = b"GORGLNK2"
SIZE = 336
LEASE_NS = 750_000_000
HEADER = struct.Struct("<8sIIQQB7sd")
LANE = struct.Struct("<hH8f3f")
MASK64 = (1 << 64) - 1

@dataclass(frozen=True)
class Lane:
    machine: int
    mask: int
    controls: tuple[float, ...]
    gate: float
    velocity: float
    pitch: float

@dataclass(frozen=True)
class Snapshot:
    sequence: int
    timestamp_ns: int
    playing: bool
    beat: float
    lanes: tuple[Lane, ...]

def decode(data: bytes) -> Snapshot:
    """Reject invalid wire, rather than coerce or reinterpret legacy packets."""
    if len(data) != SIZE:
        raise ValueError("length")
    magic, version, size, seq, ns, playing, pad, beat = HEADER.unpack_from(data)
    if (magic, version, size) != (MAGIC, 1, SIZE):
        raise ValueError("identity")
    if playing not in (0, 1) or pad != bytes(7) or not math.isfinite(beat) or beat < 0:
        raise ValueError("header")
    lanes = []
    for i in range(6):
        p = 48 + i * 48
        machine, mask, *values = LANE.unpack_from(data, p)
        if not -1 <= machine <= 191 or mask > 255:
            raise ValueError("lane identity")
        for j, value in enumerate(values[:8]):
            if mask & (1 << j):
                if not 0 <= value <= 1:
                    raise ValueError("control")
            elif data[p+4+4*j:p+8+4*j] != bytes(4):
                raise ValueError("absent control")
        gate, velocity, pitch = values[8:]
        if gate not in (0, 10) or not 0 <= velocity <= 10 or not math.isfinite(pitch):
            raise ValueError("CV")
        lanes.append(Lane(machine, mask, tuple(values[:8]), gate, velocity, pitch))
    return Snapshot(seq, ns, bool(playing), beat, tuple(lanes))

@dataclass(frozen=True)
class Edge:
    kind: str
    lane: int
    # Only note-on carries the captured, complete control snapshot.
    value: Lane | None = None

class Receiver:
    """A single selected source lifetime. Emits observed edges only.

    A first valid source endpoint is pinned until expiry or explicit rearm.
    This is selection, not authentication. Local arrival time is monotonic ns.
    """
    def __init__(self, source_port: int | None = None):
        if source_port is not None and not 1 <= source_port <= 65535:
            raise ValueError("source port")
        self.source_port = source_port
        self.peer = None
        self.last_ns = None
        self.sequence = None
        self.gates = None
        self.sounding = 0
        self.snapshot = None
        self.accepted = self.rejected = self.stale = self.foreign = 0

    def _release(self):
        edges = [Edge("off", i) for i in range(6) if self.sounding & (1 << i)]
        self.sounding = 0
        self.gates = None
        return edges

    def rearm(self):
        edges = self._release()
        self.peer = self.last_ns = self.sequence = self.snapshot = None
        return edges

    def expire(self, now_ns: int):
        if self.last_ns is not None and now_ns - self.last_ns >= LEASE_NS:
            return self.rearm()
        return []

    def receive(self, data: bytes, peer: tuple[str, int], now_ns: int):
        edges = self.expire(now_ns)
        if peer[0] != "127.0.0.1" or (self.source_port is not None and peer[1] != self.source_port) or (self.peer is not None and peer != self.peer):
            self.foreign += 1
            return edges
        try:
            snap = decode(data)
        except ValueError:
            self.rejected += 1
            return edges
        if self.sequence is not None:
            delta = (snap.sequence - self.sequence) & MASK64
            if not 0 < delta < 1 << 63:
                self.stale += 1
                return edges
        self.peer, self.last_ns, self.sequence, self.snapshot = peer, now_ns, snap.sequence, snap
        self.accepted += 1
        if not snap.playing:
            return edges + self._release()
        gates = tuple(l.gate == 10 for l in snap.lanes)
        if self.gates is not None:
            for i, (old, new, lane) in enumerate(zip(self.gates, gates, snap.lanes)):
                bit = 1 << i
                if old and not new and self.sounding & bit:
                    edges.append(Edge("off", i))
                    self.sounding &= ~bit
                elif not old and new and lane.velocity > 0:
                    edges.append(Edge("on", i, lane))
                    self.sounding |= bit
        self.gates = gates
        return edges

class Loopback:
    def __init__(self, port: int = 9477, source_port: int | None = None):
        self.state = Receiver(source_port)
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.socket.bind(("127.0.0.1", port))
            self.socket.setblocking(False)
        except BaseException:
            self.socket.close()
            raise

    def poll(self):
        # Bound work per poll; no unbounded drain of a busy socket.
        edges = self.state.expire(time.monotonic_ns())
        for _ in range(64):
            try:
                data, peer = self.socket.recvfrom(SIZE + 1)
            except BlockingIOError:
                break
            edges.extend(self.state.receive(data, peer, time.monotonic_ns()))
        return edges

    def close(self):
        self.socket.close()
        return self.state.rearm()

def main(argv=None):
    parser = argparse.ArgumentParser(description="Inspect observed GORGLNK2 loopback edges (no synthesis)")
    parser.add_argument("--port", type=int, default=9477)
    parser.add_argument("--source-port", type=int)
    args = parser.parse_args(argv)
    receiver = Loopback(args.port, args.source_port)
    try:
        while True:
            for edge in receiver.poll():
                from dataclasses import asdict
                print(json.dumps(asdict(edge)), flush=True)
            time.sleep(0.002)
    except KeyboardInterrupt:
        return 0
    finally:
        receiver.close()

if __name__ == "__main__":
    raise SystemExit(main())
