# Semantic score diff

`gorgon score-diff` compares two tracker score JSON files without loading a
launch profile or starting Studio, Rack, JACK, or PipeWire.

```sh
gorgon score-diff before.json after.json
gorgon score-diff before.json after.json --json
```

## Comparison rules

- Objects are compared by key, in sorted key order.
- Arrays are compared by position. Pattern, lane, row, and chain positions are
  musically significant, so reordering them is reported rather than ignored.
- Added, removed, and changed values retain their before and after JSON values.
- Every change has a JSON Pointer path and a category: `notes`, `automation`,
  `patterns`, `lanes`, `chain`, `bindings`, `sound`, `mix`, or `score`.
- Unknown fields are compared too. The diff does not silently discard fields
  that a newer score format may preserve.

The command does not validate the complete score schema and does not merge
files. Use the normal HydraPy validation and Gorgon conformance checks before
playing a changed score.

## Output

Human output contains one line per change and a final count:

```text
changed score     /bpm: 138 -> 140
changed notes     /patterns/0/lanes/0/cells/4/note: "C-4" -> "D-4"
2 change(s): 0 added, 0 removed, 2 changed.
```

`--json` emits the complete result:

```json
{
  "formats": {"before": "hydrapy-tracker-3", "after": "hydrapy-tracker-3"},
  "summary": {
    "total": 1,
    "added": 0,
    "removed": 0,
    "changed": 1,
    "categories": {"score": 1}
  },
  "changes": [
    {
      "path": "/bpm",
      "category": "score",
      "kind": "changed",
      "before": 138,
      "after": 140
    }
  ]
}
```

## Exit codes

- `0`: both files were read and compared, whether or not changes were found.
- `2`: a file could not be read, contained invalid JSON, or was not a score
  object with a `format` field.

To use the result in a script, parse `--json` rather than scraping human
output. A separate wrapper can choose whether differences should produce a
nonzero status.

## Tests

The feature uses only the Python standard library:

```sh
python -m unittest discover -s tests -p 'test_score_diff.py' -v
```

The tests cover identical scores, notes, automation, chains, bindings, array
reordering, additions and removals, JSON Pointer escaping, malformed input,
and both CLI output forms.
