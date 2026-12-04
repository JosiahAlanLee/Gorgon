# SoundLink loopback receiver

The GORGLNK2 v1 receiver is independent of the sequencer, Rack expander and
ByteBus LAN relay. Run from the repository root (or installed package):

```sh
python3 -m gorgon.soundlink_udp --port 9477
```

It binds IPv4 loopback only and prints observed note-on/off edges as JSON.
It is a diagnostic receiver and reusable state machine, not a Rack
instrument or MIDI/audio output. A note-on carries the captured lane
controls, mask, pitch and velocity; machine IDs are not translated.
A note-off identifies the lane. The consumer must choose a documented
instrument namespace and release policy before driving sound.

Select GORGLNK2 v1 in Leviathan's LINK controls while disabled, then enable
LINK. The default legacy UDP format is deliberately rejected here. No
automatic dual publication or UDP-to-expander conversion occurs.

The first valid source endpoint is selected until expiry or explicit
re-arm; optionally constrain it using --source-port. This is not
authentication. Invalid, foreign, duplicate and backwards packets do not
renew the 750 ms lease. Stop or expiry releases observed active notes;
resume/re-arm establishes a baseline and does not synthesize a hit from
an already-high gate. The caller must poll regularly (including during
silence) and consume the release edges from close/rearm. Each poll drains
at most 64 datagrams. No network operations enter an audio callback.

Run the dedicated conformance and receiver tests:

```sh
python3 spec/conformance/soundlink_udp.py
python3 -m unittest discover -s tests -p test_soundlink_udp.py
```

Real cross-application audition and Rack receiver/forwarding integration
are separate gates. The snapshot cannot recover lost pulses or continuous
gate retriggers, and does not synchronize sample clocks.
