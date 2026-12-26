"""Export a tracker score as a Standard MIDI File, played by HydraPy's own evaluator."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import re

from .config import LaunchError

TICKS = 1920        # per quarter note: the evaluator's own ticks, so no onset is rounded
MAX_PASSES = 256
FILE_TICKS = 0x0fffffff     # the largest time one MIDI delta can hold


def _tracker():
    try:
        from hydrapy import studio_tracker, tracker_v3
    except ImportError as exc:
        raise LaunchError(f'export-midi plays the score with HydraPy; install Gorgon in your HydraPy environment ({exc})') from exc
    return studio_tracker, tracker_v3


def load(path):
    studio_tracker, tracker_v3 = _tracker()
    try:
        document = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise LaunchError(f'Cannot read {path}: {exc}') from exc
    try:
        score = studio_tracker.validate(document)
        return score if score['format'] == tracker_v3.FORMAT else tracker_v3.upgrade(score)
    except (ValueError, KeyError, TypeError) as exc:
        raise LaunchError(f'{path} is not a playable tracker score: {exc}') from exc


def pattern_index(text):
    match = re.fullmatch(r'([A-Ha-h])(0?[1-9]|1[0-6])', text)
    if not match:
        raise LaunchError(f'Unknown pattern {text!r}; use its code, A01 to H16')
    return 'ABCDEFGH'.index(match[1].upper()) * 16 + int(match[2]) - 1


def _varlen(value):
    out = [value & 0x7f]
    while value := value >> 7:
        out.append(value & 0x7f | 0x80)
    return bytes(reversed(out))


def _meta(kind, data):
    return bytes([0xff, kind]) + _varlen(len(data)) + data


def _text(kind, text):
    return _meta(kind, text.encode('utf-8'))


def _track(name, events, end):
    """One MTrk chunk. Of events at one tick, the lower rank comes first (note-offs before note-ons)."""
    body, now = _varlen(0) + _text(3, name), 0
    for tick, _, data in sorted(events, key=lambda event: event[:2]):
        body += _varlen(tick - now) + data
        now = tick
    body += _varlen(end - now) + _meta(0x2f, b'')
    return b'MTrk' + len(body).to_bytes(4, 'big') + body


def _conductor(score, tracker_v3, entries, passes):
    """Tempo, bar lines, a marker per pattern and a cue per scene change. Returns the events and the length."""
    events = [(0, 0, _meta(0x51, round(60_000_000 / score['bpm']).to_bytes(3, 'big')))]
    now, signature = 0, None
    for p in entries * passes:
        pattern = score['patterns'][p]
        w, rows, bar, _ = tracker_v3.geometry(pattern)
        top, bottom = bar, 4 * TICKS // w
        while top % 2 == 0 and bottom > 4:
            top, bottom = top // 2, bottom // 2
        if signature != (top, bottom):
            signature = top, bottom
            events.append((now, 1, _meta(0x58, bytes([top, bottom.bit_length() - 1, 24, 8]))))
        code, name = tracker_v3.code(p), pattern['name'] if pattern else ''
        events.append((now, 2, _text(6, code if name in ('', code) else f'{code} {name}')))
        for scene in pattern.get('scenes', []) if pattern else []:
            events.append((now + scene['r'] * w, 3, _text(7, f"SCENE {scene['name']}")))
        now += w * rows
    return events, now


def render(score, pattern=None, passes=1, fill=False, gate=.5):
    """``(file bytes, summary)`` for the song, or for one pattern looped."""
    studio_tracker, tracker_v3 = _tracker()
    if not 1 <= passes <= MAX_PASSES:
        raise LaunchError(f'--passes must be 1–{MAX_PASSES}')
    if not .01 <= gate <= 1:
        raise LaunchError('--gate must be 0.01–1')
    # A saved score remembers whether the editor was looping a pattern. The export says what it plays instead.
    score = copy.deepcopy(score)
    score['loop'] = pattern is not None
    if pattern is not None:
        score['pattern'] = pattern
    conductor, end = _conductor(score, tracker_v3, tracker_v3.timeline(score).entries, passes)
    if end > FILE_TICKS:
        raise LaunchError('That is too long for one MIDI file; use fewer --passes')
    transport = {'tick': 0, 'fill': [{'at': 0, 'on': bool(fill)}]}
    hits = [[] for _ in range(tracker_v3.LANE_COUNT)]
    for candidate in tracker_v3.evaluate(score, transport, 0, end):
        if candidate['fires']:
            hits[candidate['lane']].append(candidate)

    tracks, lanes, locks, moved = [_track('Gorgon', conductor, end)], [], 0, 0
    for index, lane in enumerate(hits):
        name = score['lanes'][index]['name'] or f'Lane {index + 1}'
        events, pitch = [], 60          # AIR keeps the lane's held pitch, which starts at C4 (0 V)
        for k, hit in enumerate(lane):
            midi = studio_tracker.note_midi(hit['note'])
            if midi is not None:
                pitch = midi + score['key'] - 2     # the transposition the CV and audition apply
                if pitch > 127:                     # F or G minor can lift a G9 past MIDI's top note
                    pitch -= 12
                    moved += 1
            on = hit['at']
            off = on + max(1, round(tracker_v3.gate_duration(hit, gate)))
            if k + 1 < len(lane):
                off = min(off, lane[k + 1]['at'])   # each lane is monophonic
            velocity = min(127, max(1, round(hit['vel'])))
            events.append((on, 1, bytes([0x90 | index, pitch, velocity])))
            events.append((min(off, end), 0, bytes([0x80 | index, pitch, 0])))
            locks += bool(hit['locks'])
        tracks.append(_track(name, events, end))
        lanes.append(dict(name=name, notes=len(lane), muted=score['mutes'][index]))
    header = b'MThd' + (6).to_bytes(4, 'big') + b''.join(n.to_bytes(2, 'big') for n in (1, len(tracks), TICKS))
    return header + b''.join(tracks), dict(lanes=lanes, seconds=end / TICKS * 60 / score['bpm'],
                                           bpm=score['bpm'], locks=locks, moved=moved)


def export(source, output, *, pattern=None, passes=1, fill=False, gate=.5, force=False):
    data, summary = render(load(source), None if pattern is None else pattern_index(pattern), passes, fill, gate)
    output = Path(output).expanduser()
    if output.exists() and os.path.samefile(source, output):
        raise LaunchError('The MIDI file would replace the score itself; choose another --output')
    try:
        with open(output, 'wb' if force else 'xb') as stream:
            stream.write(data)
    except FileExistsError as exc:
        raise LaunchError(f'{output} already exists; add --force to replace it') from exc
    return summary


def describe(output, summary):
    minutes, seconds = divmod(round(summary['seconds']), 60)
    lines = [f"{output}: {minutes}:{seconds:02d} at {summary['bpm']:g} BPM"]
    for channel, lane in enumerate(summary['lanes'], 1):
        note = ' (muted in the score)' if lane['muted'] else ''
        lines.append(f"  channel {channel}  {lane['name']}: {lane['notes']} notes{note}")
    if summary['moved']:
        lines.append(f"  {summary['moved']} notes were above MIDI's top note and moved down an octave")
    if summary['locks']:
        lines.append(f"  {summary['locks']} notes have sound locks, which MIDI notes cannot carry")
    return '\n'.join(lines)
