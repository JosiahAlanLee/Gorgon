"""Semantic, deterministic diffs for Gorgon tracker score JSON documents."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ScoreDiffError(ValueError):
    """A score could not be read or compared."""


def _pointer_token(value: object) -> str:
    return str(value).replace('~', '~0').replace('/', '~1')


def _category(path: str) -> str:
    parts = path.strip('/').split('/')
    if not parts or not parts[0]:
        return 'score'
    root = parts[0]
    if root == 'patterns' and len(parts) > 2:
        if 'cells' in parts:
            return 'notes'
        if 'keys' in parts or 'scenes' in parts or 'easing' in parts:
            return 'automation'
        if 'lanes' in parts:
            return 'lanes'
        return 'patterns'
    return {
        'chain': 'chain',
        'bindings': 'bindings',
        'lanes': 'lanes',
        'sound': 'sound',
        'sounds': 'sound',
        'mutes': 'mix',
        'modes': 'mix',
    }.get(root, 'score')


def _compare(before: Any, after: Any, path: str, changes: list[dict[str, Any]]) -> None:
    if type(before) is not type(after):
        changes.append(dict(path=path or '/', category=_category(path), kind='changed', before=before, after=after))
        return
    if isinstance(before, dict):
        for key in sorted(set(before) | set(after)):
            child = f"{path}/{_pointer_token(key)}"
            if key not in before:
                changes.append(dict(path=child, category=_category(child), kind='added', before=None, after=after[key]))
            elif key not in after:
                changes.append(dict(path=child, category=_category(child), kind='removed', before=before[key], after=None))
            else:
                _compare(before[key], after[key], child, changes)
        return
    if isinstance(before, list):
        common = min(len(before), len(after))
        for index in range(common):
            _compare(before[index], after[index], f'{path}/{index}', changes)
        for index in range(common, len(before)):
            child = f'{path}/{index}'
            changes.append(dict(path=child, category=_category(child), kind='removed', before=before[index], after=None))
        for index in range(common, len(after)):
            child = f'{path}/{index}'
            changes.append(dict(path=child, category=_category(child), kind='added', before=None, after=after[index]))
        return
    if before != after:
        changes.append(dict(path=path or '/', category=_category(path), kind='changed', before=before, after=after))


def diff_scores(before: Any, after: Any) -> dict[str, Any]:
    """Return all semantic changes between two decoded score documents.

    Object keys are compared by name and arrays by position. Array position is
    significant for patterns, lanes, rows, and chain entries, so reordering those
    items is correctly reported as a musical change rather than ignored.
    """
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ScoreDiffError('Both scores must be JSON objects')
    if 'format' not in before or 'format' not in after:
        raise ScoreDiffError('Both scores must contain a format field')
    changes: list[dict[str, Any]] = []
    _compare(before, after, '', changes)
    counts = {kind: sum(change['kind'] == kind for change in changes) for kind in ('added', 'removed', 'changed')}
    categories: dict[str, int] = {}
    for change in changes:
        category = change['category']
        categories[category] = categories.get(category, 0) + 1
    return {
        'formats': {'before': before['format'], 'after': after['format']},
        'summary': {'total': len(changes), **counts, 'categories': dict(sorted(categories.items()))},
        'changes': changes,
    }


def load_score(path: str | Path) -> Any:
    source = Path(path)
    try:
        value = json.loads(source.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ScoreDiffError(f'{source}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}') from exc
    except OSError as exc:
        raise ScoreDiffError(f'{source}: {exc.strerror or exc}') from exc
    if not isinstance(value, dict):
        raise ScoreDiffError(f'{source}: score must be a JSON object')
    return value


def _display(value: Any) -> str:
    if value is None:
        return '∅'
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False)


def format_human(result: dict[str, Any]) -> str:
    changes = result['changes']
    if not changes:
        return 'No semantic score changes.\n'
    lines = []
    for change in changes:
        lines.append(f"{change['kind']:7} {change['category']:9} {change['path']}: {_display(change['before'])} -> {_display(change['after'])}")
    summary = result['summary']
    lines.append(f"{summary['total']} change(s): {summary['added']} added, {summary['removed']} removed, {summary['changed']} changed.")
    return '\n'.join(lines) + '\n'
