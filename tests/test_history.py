"""History listing does not modify or execute source media or jobs."""
import json
import tempfile
import unittest
from pathlib import Path
from video_rip_studio.history import list_history, read_history_report

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def report(self, name, statuses):
        path = self.folder / ('kuyruk-' + name + '.json')
        path.write_text(json.dumps({'schema_version': 1,
                                    'jobs': [{'status': s} for s in statuses]}), encoding='utf-8')
        return path

    def test_aggregate_and_filter(self):
        self.report('completed', ['completed', 'completed'])
        self.report('failed', ['completed', 'failed'])
        self.report('pending', ['running', 'cancelled'])
        self.assertEqual(len(list_history(self.folder)), 3)
        self.assertEqual(len(list_history(self.folder, 'completed')), 1)
        self.assertEqual(len(list_history(self.folder, 'failed')), 1)
        self.assertEqual(len(list_history(self.folder, 'unfinished')), 1)
        pending = list_history(self.folder, 'unfinished')[0]
        self.assertEqual((pending.unfinished, pending.cancelled), (1, 1))

    def test_does_not_traverse_subdirectories_or_nonmatching_files(self):
        nested = self.folder / 'nested'
        nested.mkdir()
        (nested / 'kuyruk-nested.json').write_text('{}')
        self.report('good', ['completed'])
        (self.folder / 'unrelated.json').write_text('{}')
        self.assertEqual(len(list_history(self.folder)), 1)

    def test_invalid_reports_are_skipped(self):
        self.report('good', ['completed'])
        self.report('bad', ['not-a-status'])
        (self.folder/'kuyruk-broken.json').write_text('{')
        self.assertEqual(len(list_history(self.folder)), 1)
        with self.assertRaises(ValueError):
            read_history_report(self.folder/'kuyruk-bad.json')

    def test_oversized_report_is_rejected(self):
        path = self.folder / 'kuyruk-huge.json'
        path.write_bytes(b' ' * (2*1024*1024 + 1))
        with self.assertRaises(ValueError):
            read_history_report(path)

    def test_invalid_filter_is_rejected(self):
        with self.assertRaises(ValueError):
            list_history(self.folder, 'arbitrary')

if __name__ == '__main__':
    unittest.main()
