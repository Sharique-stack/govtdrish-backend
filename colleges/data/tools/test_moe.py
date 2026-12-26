import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from moe import fetch_all  # noqa: E402


def server(total):
    """A fake data.gov.in resource with `total` records, served `limit` at a time."""
    calls = []

    def get(offset, limit):
        calls.append((offset, limit))
        records = [{"college_name": f"College {n}"} for n in range(offset, min(offset + limit, total))]
        return {"total": total, "count": len(records), "records": records}

    return get, calls


class FetchAllTests(unittest.TestCase):
    def test_every_record_is_collected_in_pages(self):
        get, calls = server(2500)
        records = fetch_all(get, page_size=1000)
        self.assertEqual(len(records), 2500)
        self.assertEqual(records[0]["college_name"], "College 0")
        self.assertEqual(records[-1]["college_name"], "College 2499")
        self.assertEqual(calls, [(0, 1000), (1000, 1000), (2000, 1000)])

    def test_an_exact_multiple_of_the_page_size_stops(self):
        get, calls = server(2000)
        self.assertEqual(len(fetch_all(get, page_size=1000)), 2000)
        self.assertEqual(len(calls), 2)

    def test_a_short_count_is_an_error_not_a_quiet_gap(self):
        def get(offset, limit):
            return {"total": 10, "count": 3, "records": [{"college_name": "x"}] * 3} if offset == 0 else {"total": 10, "count": 0, "records": []}

        with self.assertRaises(RuntimeError):
            fetch_all(get, page_size=5)

    def test_an_empty_resource_is_empty(self):
        get, _ = server(0)
        self.assertEqual(fetch_all(get, page_size=1000), [])


if __name__ == "__main__":
    unittest.main()
