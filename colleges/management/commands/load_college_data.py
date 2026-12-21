from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from colleges.loader import load_college_data


class Command(BaseCommand):
    help = "Load the college CSV files from colleges/data, filling empty fields only."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Validate and report, then roll back.")
        parser.add_argument("--data-dir", default=None, help="Directory holding the CSV files.")

    def handle(self, *args, **options):
        data_dir = Path(options["data_dir"]) if options["data_dir"] else Path(settings.BASE_DIR) / "colleges" / "data"
        report = load_college_data(data_dir, dry_run=options["dry_run"])
        self.stdout.write(report.summary())
        for conflict in report.conflicts:
            self.stdout.write(f"CONFLICT {conflict.record} {conflict.field}: database {conflict.db_value!r}, file {conflict.file_value!r}")
        for error in report.errors:
            self.stdout.write(f"ERROR {error.file}:{error.line}: {error.message}")
        if report.errors:
            raise CommandError(f"{len(report.errors)} error(s) in the data files; nothing was loaded.")
        if options["dry_run"]:
            self.stdout.write("Dry run: nothing was saved.")
