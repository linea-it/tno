import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from refresh_bsp_by_soln_date import (
    load_portal_csv,
    lookup_soln,
    resolve_portal_identity,
    row_folder_name,
    row_portal_name,
)


def _write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["name", "alias", "principal_designation"]
        )
        writer.writeheader()
        writer.writerows(rows)


class TestRefreshPortalIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.tmp.name) / "portal.csv"
        _write_csv(
            self.csv_path,
            [
                {
                    "name": "Petererwin",
                    "alias": "Petererwin",
                    "principal_designation": "1990 MG",
                },
                {
                    "name": "1990 AB",
                    "alias": "1990AB",
                    "principal_designation": "1990 AB",
                },
            ],
        )
        self.index = load_portal_csv(self.csv_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_current_alias_folder_resolves(self):
        row, status, matches = resolve_portal_identity("Petererwin", self.index)
        self.assertEqual(status, "ok")
        self.assertEqual(row["name"], "Petererwin")
        self.assertEqual(len(matches), 1)

    def test_provisional_folder_resolves_to_current_name(self):
        row, status, _matches = resolve_portal_identity("1990MG", self.index)
        self.assertEqual(status, "ok")
        self.assertEqual(row["name"], "Petererwin")
        self.assertEqual(row["alias"], "Petererwin")
        self.assertEqual(row["principal_designation"], "1990 MG")

    def test_unresolved_folder(self):
        row, status, matches = resolve_portal_identity("1999ZZ", self.index)
        self.assertIsNone(row)
        self.assertEqual(status, "unresolved")
        self.assertEqual(matches, [])

    def test_ambiguous_alias(self):
        path = Path(self.tmp.name) / "dup.csv"
        _write_csv(
            path,
            [
                {
                    "name": "One",
                    "alias": "Dup",
                    "principal_designation": "2000 AA",
                },
                {
                    "name": "Two",
                    "alias": "Dup",
                    "principal_designation": "2000 BB",
                },
            ],
        )
        index = load_portal_csv(path)
        row, status, matches = resolve_portal_identity("Dup", index)
        self.assertIsNone(row)
        self.assertEqual(status, "ambiguous")
        self.assertEqual(sorted(item["name"] for item in matches), ["One", "Two"])

    def test_emit_uses_only_current_name(self):
        self.assertEqual(
            row_portal_name(
                {
                    "name": "Petererwin",
                    "provisional_designation": "1990 MG",
                }
            ),
            "Petererwin",
        )
        self.assertIsNone(
            row_portal_name({"provisional_designation": "1990 MG", "alias": "1990MG"})
        )

    def test_lookup_uses_portal_principal_designation(self):
        soln = datetime(2026, 6, 5, 11, 47, 19, tzinfo=timezone.utc)
        index = {"by_spkid": {}, "by_name": {"1995 UD2": soln, "1995UD2": soln}}
        identity = {
            "name": "AAVSO",
            "alias": "AAVSO",
            "principal_designation": "1995 UD2",
        }
        designation, found = lookup_soln(index, "AAVSO", {"spkid": None}, {}, identity)
        self.assertEqual(designation, "1995 UD2")
        self.assertEqual(found, soln)

    def test_download_folder_prefers_disk_folder(self):
        self.assertEqual(
            row_folder_name({"folder": "1990MG", "alias": "Petererwin"}),
            "1990MG",
        )
        self.assertEqual(row_folder_name({"alias": "1990MG"}), "1990MG")


if __name__ == "__main__":
    unittest.main()
