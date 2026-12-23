import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gorgon.score_diff import ScoreDiffError, diff_scores, format_human, load_score


def score():
    return {
        'format': 'hydrapy-tracker-3',
        'bpm': 138,
        'key': 'D minor',
        'chain': ['A01', 'A02'],
        'bindings': {'z': 'Dolly Z'},
        'patterns': [{
            'name': 'A01',
            'lanes': [{'len': 4, 'cells': [None, {'note': 'C-4', 'vel': 100}, None, None], 'transforms': []}],
            'keys': {'z': {'0': 0.0, '2': 0.5}},
        }],
    }


class ScoreDiffTests(unittest.TestCase):
    def test_identical_scores_have_no_changes(self):
        result = diff_scores(score(), score())
        self.assertEqual(result['summary']['total'], 0)
        self.assertEqual(format_human(result), 'No semantic score changes.\n')

    def test_note_automation_chain_and_binding_changes_are_classified(self):
        before = score()
        after = score()
        after['bpm'] = 140
        after['chain'][1] = 'A03'
        after['bindings']['z'] = 'Roll'
        after['patterns'][0]['lanes'][0]['cells'][1]['note'] = 'D-4'
        after['patterns'][0]['lanes'][0]['cells'][1]['vel'] = 90
        after['patterns'][0]['keys']['z']['2'] = 0.75
        result = diff_scores(before, after)
        categories = {change['category'] for change in result['changes']}
        self.assertEqual(categories, {'score', 'chain', 'bindings', 'notes', 'automation'})
        self.assertEqual(result['summary']['total'], 6)
        note = next(change for change in result['changes'] if change['path'].endswith('/note'))
        self.assertEqual(note['before'], 'C-4')
        self.assertEqual(note['after'], 'D-4')

    def test_array_reordering_is_not_ignored(self):
        before = score()
        after = score()
        after['chain'] = list(reversed(after['chain']))
        result = diff_scores(before, after)
        self.assertEqual(result['summary']['total'], 2)
        self.assertTrue(all(change['category'] == 'chain' for change in result['changes']))

    def test_added_and_removed_values_are_reported(self):
        before = score()
        after = score()
        del after['bindings']
        after['seed'] = 42
        result = diff_scores(before, after)
        kinds = {change['path']: change['kind'] for change in result['changes']}
        self.assertEqual(kinds['/bindings'], 'removed')
        self.assertEqual(kinds['/seed'], 'added')

    def test_json_pointer_escaping(self):
        before = score()
        after = score()
        before['bindings']['a/b~c'] = 1
        after['bindings']['a/b~c'] = 2
        result = diff_scores(before, after)
        self.assertEqual(result['changes'][0]['path'], '/bindings/a~1b~0c')

    def test_invalid_documents_are_rejected(self):
        with self.assertRaises(ScoreDiffError):
            diff_scores([], score())
        with self.assertRaises(ScoreDiffError):
            diff_scores({}, score())

    def test_load_score_reports_json_location(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.json'
            path.write_text('{bad\n', encoding='utf-8')
            with self.assertRaisesRegex(ScoreDiffError, r'line 1, column 2'):
                load_score(path)

    def test_cli_json_and_human_output_without_a_launch_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            before = Path(directory) / 'before.json'
            after = Path(directory) / 'after.json'
            changed = score()
            changed['bpm'] = 141
            before.write_text(json.dumps(score()), encoding='utf-8')
            after.write_text(json.dumps(changed), encoding='utf-8')
            root = Path(__file__).resolve().parents[1]
            base = [sys.executable, '-m', 'gorgon', 'score-diff', str(before), str(after)]
            human = subprocess.run(base, cwd=root, text=True, capture_output=True, check=False)
            self.assertEqual(human.returncode, 0, human.stderr)
            self.assertIn('/bpm: 138 -> 141', human.stdout)
            machine = subprocess.run(base + ['--json'], cwd=root, text=True, capture_output=True, check=False)
            self.assertEqual(machine.returncode, 0, machine.stderr)
            self.assertEqual(json.loads(machine.stdout)['summary']['total'], 1)


if __name__ == '__main__':
    unittest.main()
