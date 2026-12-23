from pathlib import Path

from django.conf import settings
from django.test import TestCase

from colleges.loader import load_college_data


class CommittedDataTests(TestCase):
    def test_committed_data_files_have_no_errors(self):
        report = load_college_data(Path(settings.BASE_DIR) / "colleges" / "data", dry_run=True)
        self.assertEqual(report.errors, [])
        self.assertGreaterEqual(report.created["college"], 300)
