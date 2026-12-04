# SoundLink UDP snapshot v1 (GORGLNK2)

Proposed normative byte contract, pending review/merge. This is the next
contract slice after [the transport boundary proposal](soundlink-transport-boundary.md).
It defines a *snapshot*, not an event stream or a Rack expander ABI.

## Wire format

One datagram, exactly 336 octets. No native struct casts. All numeric fields
are little-endian; floats are IEEE-754 binary32/binary64. Offsets are decimal.

| Offset | Type / size | Meaning |
| --- | --- | --- |
| 0 | 8 bytes | Literal ASCII GORGLNK2 (47 4f 52 47 4c 4e 4b 32) |
| 8 | u32 | Version 1, within this new magic family |
| 12 | u32 | Total byte length, 336 |
| 16 | u64 | Snapshot sequence, starts at 1 and increases modulo 2^64 |
| 24 | u64 | Sender-local monotonic elapsed nanoseconds, not wall time |
| 32 | u8 | Playing: 0 or 1 |
| 33 | 7 bytes | Reserved, all zero |
| 40 | f64 | Transport beat, finite, nonnegative; may jump/loop |
| 48 | 6 x 48 bytes | Six lane records, ordered 0–5 |

Lane base = 48 + 48 * lane:

| Relative offset | Type | Meaning |
| --- | --- | --- |
| 0 | i16 | Machine -1 = unspecified; 0–191 = configured namespace ID |
| 2 | u16 | Presence mask for eight controls; upper eight bits zero |
| 4 | 8 x f32 | Controls p1–p8, normalized 0..1 if present |
| 36 | f32 | Gate volts: exactly 0 or 10 |
| 40 | f32 | Velocity volts: 0..10 |
| 44 | f32 | Pitch volts, 1 V/oct, C4 (MIDI 60) = 0; finite |

All floating fields must be finite. Masked-off controls have no semantic
value and **must be encoded as positive-zero bits**; reject any other
encoding in this new family. Present controls and CV/beat values may
contain either signed zero; preserve their bits on decode/re-encode.
Reject out-of-range values; do not clamp or infer a different scale.
The pitch is not constrained to a MIDI note range. A consumer that only
supports MIDI must report or explicitly handle out-of-range notes.

The source's machine numbering and parameter mappings are configured
out of band, not inferred from the number. Unsupported IDs must be
reported; do not substitute an unrelated program. Program banks,
mixer locks and explicit note events are not carried by this packet.

## Adapter and legacy compatibility

Leviathan's existing 336-byte v2 datagram starts with numeric magic
0x474f5247534e4431 encoded little-endian (31 44 4e 53 47 52 4f 47)
and u32 version 2. Keep the legacy encoder/decoder unchanged; its
reserved/masked values and pitch origin are not retroactively constrained
by v1 rules. Gorgon Rack v1/v2 remains its existing receiver-owned
232/328-byte native ABI. Do not read an unknown expander buffer to
guess its capacity. Strictly dispatch network datagrams by configured
protocol, exact length, magic and version; a v1 decoder must reject the
legacy wire and Rack packet, and vice versa. Do not infer format from
payload values. A sender emits only the explicitly selected mode; legacy
remains the application default during migration. UDP remains loopback
(port 9477 default); no discovery or remote commands.

Before writing v1, an adapter must convert pitch relative to its actual
configured pitch zero: v1_pitch = source_pitch + (source_zero_midi - 60)/12.
For a Gorgon Rack source (C4 zero), pitch is unchanged. Raw 0..127 controls
map to normalized value/127 only where the receiver's declared machine
and control mapping permits that conversion. Rack normalized velocity
maps to volts by multiplication by 10. Reverse mappings require documented
rounding and supported program IDs; never round an unspecified control
into a present zero. Preserve mask; canonicalize absent slots to +0.
Reject invalid source values rather than coercing them into valid packets.

## Delivery and state

This is a best-effort held-state snapshot. Sequence numbers order
snapshots within one selected sender lifetime, not notes. The receiver
uses a local monotonic arrival clock; do not compare sender-relative
nanoseconds to the local clock. For an armed receiver, accept a first
valid packet as a baseline, then only modular-forward sequence deltas
1..2^63-1; duplicates, backwards and exactly half-range deltas are
discarded. A valid forward snapshot renews a 750 ms local state lease.
At expiry, stop/disconnect or explicit source change, invalidate held
state and release pitched notes. Re-arm on the next valid packet as a
baseline; no synthetic rising edge from an already-high initial gate.
A stopped snapshot is valid but inactive regardless of lane gates;
it does not create note events. On resume/re-arm establish a baseline
before detecting later observed edges. Do not reconstruct missed hits,
retrigger from changes to parameters, or assume beat monotonicity.
After a process restart with reset sequence, recovery requires lease
expiry or explicit re-arm; no session identifier exists in this format.
A delayed old packet after re-arm cannot be distinguished from a fresh
sender solely by this format. A future event protocol needs session
identity, clock-domain mapping and bounded late-event handling.

These rules do not change Rack v1/v2 frame-age checks, Score v3,
ByteBus BBL1/BBQ1/BBC1 leases or the audio clock.

## Conformance

[fixtures/soundlink-udp-v1.txt](fixtures/soundlink-udp-v1.txt) is the
checked-in wire fixture, one case per line: name, accept/reject, lowercase
hex bytes (or - for empty). The positive vectors cover all lane offsets,
little-endian sequence/timestamp, signed pitch, sparse masks, signed zero,
and stopped state. Rejection cases cover the distinct legacy identity,
Rack v2 shape, truncation/extension, header fields, reserved bytes,
invalid masks/machines, nonfinite and out-of-range controls/CV/beat.
Masked-off nonzero and negative zero are rejected. No fixture grants a
machine ID a universal semantic meaning.

The independent Python, C++17 and Rust standard-library conformance
readers in conformance/ verify acceptance and exact re-encoding of
accepted packets. They are spec test programs, not production receivers.
Run python3 spec/conformance/soundlink_udp.py from the repository root
(with C++17 compiler and rustc available). The dedicated CI workflow
runs the same tests without Rack SDK or HydraPy. Real UDP interoperability
with Leviathan, receiver lifecycle integration and the expander chain
remain subsequent implementation gates.
