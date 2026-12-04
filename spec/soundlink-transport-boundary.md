# SoundLink transport boundary and receiver evolution (proposal)

Status: proposed, not an implemented wire revision. First contract-only
slice of the December 2026 Gorgon–Leviathan convergence roadmap.
Baseline: Gorgon 71d10e9208f97f6d367eeec023de1098cd51d641,
Leviathan a08907d433faf81a7075a58d4dde55a75dfebc50.
No change to Score v3, the clock evaluator, ByteBus BBL1/BBQ1/BBC1,
the HydraPy pin, existing packet bytes or any running client.

## 1. Existing contracts: keep them distinct

| Property | Rack expander v1/v2 | Leviathan loopback UDP v2 |
| --- | --- | --- |
| Domain | Receiver-owned in-process double buffer | Explicit little-endian serialized datagram |
| Magic | Integer 0x474f5247534e4431 | Same integer, encoded LE |
| Version | 1 / 2 | 2 |
| Size | 232 / 328 bytes | 336 bytes |
| Header | 40 B: frame, transport, reset, moving | 48 B: sequence, elapsed timestamp, playing, pad, beat |
| Lane | 48 B, 4 / 6 lanes | 48 B, 6 lanes |
| Machine | External backend ID or -1 | Leviathan machine ID or -1 |
| Parameters | Raw 0..127 on masked entries | Normalized 0..1 on masked entries |
| Velocity | 0..1 | CV volts, nominal 0..10 |
| Pitch | C4=0 V, 1 V/oct | CV volts; verify source pitch convention at adapter |
| Clock | Rack engine sample frame | Sender's local elapsed time |

The old magic is a numeric constant. Its LE UDP bytes are **31 44 4e
53 47 52 4f 47**, not the literal ASCII string GORGSND1. This fact must
be covered by golden vectors, not fixed by changing the old encoding.
Never reinterpret a 336-byte UDP buffer as a Rack expander packet,
nor infer parameter scale from value magnitude. Existing strict size
validation already prevents direct acceptance of the other v2 layout;
the issue is ambiguous protocol identity and the absence of a semantic
translation, not a demonstrated silent cross-decoding bug.

## 2. Proposed migration, first implementation after ratification

Reserve the literal eight ASCII bytes `GORGLNK2` for a separately
specified UDP snapshot family. Do not reuse the existing magic/version
pair for new network formats. The initial migration proposal keeps the
existing 336-byte offsets and explicitly defines the parameter and
velocity scales, but uses the new literal magic and version 1 *within
that new family*. Treat the legacy wire as a separately named mode.
Send exactly one explicitly selected format, retaining legacy default
until its receivers and compatibility tests are available. Do not
automatically broadcast both. The final byte contract and test vectors
must be ratified in a subsequent spec change before sender/receiver code.

A translation adapter must declare its machine-ID and program namespace
mapping, pitch-zero convention, raw-to-normalized parameter conversion
and velocity conversion. Masked-off controls stay unspecified. The
source's machine numbering is not a universal instrument namespace.
Missing mappings are reported; unsupported programs never select an
unrelated instrument. No score change is necessary to preserve this
boundary.

A UDP state snapshot can lose an entire gate pulse between sends or
during packet loss. A sender-relative timestamp is not a Rack frame,
and a snapshot sequence is not a note-event sequence. No promise of
sample-accurate delivery, gate reconstruction, retrigger recovery or
cross-host clock sync follows from this migration. Explicit timestamped
events, session IDs, a bounded queue, late-event policy and clock-domain
mapping require a separate contract. Keep the legacy link semantics
specified in sound-locks.md for existing Rack consumers.

## 3. Rack compatibility and daisy chain

Keep v1/v2 layouts, raw ranges and the current receiver identity checks
intact. A compatible new BSD receiver may implement the public contract
from spec/sound-link.hpp independently of AGPL adapter code. Use only
the receiver-owned producer/consumer message buffers and requested flip;
never write into a buffer based solely on magic sniffing. An adjacent
arbitrary Rack module may expose a null, unrelated or shorter buffer.
Establish a typed/known compatible capability before reading its header
or writing a packet. The exact capability mechanism (registered
plugin/model identity or agreed Rack API handshake) is a design gate.

A future expander revision must carry declared lane subscriptions and
a bounded hop count, preserve the original producer frame, document
per-hop latency, reject stale frames with an explicit hop-aware bound,
and define behavior on disconnect/stop. Do not mutate an event's lane
payload while forwarding to an independent subscriber. Lane claims are
routing policy, not authorization. Existing legacy terminal receivers
must remain valid. Add a three-module fixture (OtisKit → Vastish →
CZish) including unsupported neighbors, stale/wrong headers, no receiver,
repatch, reset, and two consumers subscribing to the same lane. Preserve
the existing hit semantics: rising gate while moving and nonzero
velocity; pitched receivers release on fall; drum receivers ring out;
no note synthesized from a parameter change alone.

## 4. Programs and shared DSP

Eight per-hit controls are not a V.A.S.T. multi-layer patch or an OPZ/CZ
register dump. Program selection must resolve a receiver-local,
versioned bank/program identifier, and independently map p1..p8 to
documented modulation/control inputs. Program upload/registration belongs
off the audio thread, not in the snapshot or BBC1 health frames.
Mixer locks are a separate masked field proposal (pan -1..1, sends 0..1);
do not repurpose an existing v2 field.

The Rust DSP FFI should live in a thin separate host crate, not add
allocator or host dependencies to leviathan-dsp. Start with a single
stable merged kernel and an opaque handle, explicit ABI version, rate,
state size/alignment, checked parameter data, caller-owned PCM/delay
buffers and allocation only at construction. No unwinding across C ABI,
no ownership transfer by implicit Rust layout, no callback locks or
I/O. Verify direct Rust vs C-ABI output with identical inputs, reset and
rate changes before connecting a Rack panel. Compare Rack-host output
with an explicit floating-point tolerance where platform or host
arithmetic differs; exact same-kernel vectors are the stricter internal
gate. Preserve attribution and audit actual Rack SDK/linking
distribution obligations independently of the DSP source license.

## 5. Acceptance sequence

1. Ratify the transport/identity boundary; specify new byte vectors
   and explicit legacy compatibility policy. No HydraPy pin move.
2. Implement the matching loopback codec and tests independently of
   the Rack expander changes; reject wrong sizes, magic, scale and
   invalid finite/range fields. Preserve exact legacy datagrams.
3. Ratify receiver capability, lane/program addressing and hop semantics;
   then implement the clean-room receiver and forwarding tests.
4. Add shared DSP ABI against an actual merged kernel. The baseline
   vast_k26.rs is the three-stage tracker voice, not evidence that the
   separate 31-algorithm engine is already available. Do not promise
   31-algorithm Rack parity until the actual source and tests are merged.
5. Separately scope BBC1 telemetry/persistence and Score v3.1 changes.
   Only the latter require the score/evaluator spec-first HydraPy/Rack
   implementation sequence. A Rack process is sample-driven; do not
   equate individual Module::process calls with host audio callbacks
   or queue drops with device xruns. Unsupported metrics remain unknown.

This document does not ratify the proposed new family, add network
commands, alter ByteBus leases or change any existing signal semantics.
