import json
import tempfile
import unittest
from pathlib import Path

from research.harness2_adk2.inspector import encode_reports, write_inspector


class InspectorTests(unittest.TestCase):
    def test_source_text_cannot_close_inert_data_block(self):
        payload = [{'tasks': [{'text': '</script><script>alert(1)</script>&'}]}]
        encoded = encode_reports(payload)
        self.assertNotIn('<', encoded)
        self.assertNotIn('&', encoded)
        self.assertEqual(json.loads(encoded), payload)

    def test_empty_run_rejected(self):
        for value in ([], [{'tasks': []}], [{'tasks': None}]):
            with self.assertRaises(ValueError):
                encode_reports(value)

    def test_build_embeds_data_and_no_external_dependencies(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'inspector.html'
            write_inspector([{'tasks': [{'id': 'one'}]}], output)
            html = output.read_text()
            self.assertNotIn('__REPORTS__', html)
            self.assertNotIn('fetch(', html)
            self.assertNotIn('innerHTML', html)
            self.assertIn('Load your run.json', html)
