import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
from asteroid.asteroid import Asteroid
from dao.asteroid import (
    AsteroidDao,
    classify_name_tokens,
    format_token_report,
    normalize_name_tokens,
)
from dao.occultation import OccultationDao
from sqlalchemy import Column, MetaData, String, Table


def _asteroid_dao_without_db():
    metadata = MetaData()
    table = Table(
        "tno_asteroid",
        metadata,
        Column("name", String),
        Column("number", String),
        Column("base_dynclass", String),
        Column("dynclass", String),
        Column("alias", String),
        Column("principal_designation", String),
    )
    dao = AsteroidDao.__new__(AsteroidDao)
    dao.tbl = table
    return dao


def _bare_asteroid(inputs, work, alias="Petererwin", prov="1990 MG"):
    asteroid = Asteroid.__new__(Asteroid)
    asteroid.name = "Petererwin"
    asteroid.alias = alias
    asteroid.provisional_designation = prov
    asteroid._Asteroid__INPUTS_PATH = str(inputs)
    asteroid.path = str(work)
    asteroid.bsp_jpl = {"filename": "%s.bsp" % alias}
    asteroid.get_log = lambda: None
    return asteroid


class _Col:
    def __init__(self, name):
        self.name = name


class TestNameTokens(unittest.TestCase):
    def test_strip_and_drop_empty_tokens(self):
        self.assertEqual(
            normalize_name_tokens(" Petererwin, ,1990 MG, "),
            ["Petererwin", "1990 MG"],
        )
        self.assertEqual(normalize_name_tokens(""), [])
        self.assertEqual(normalize_name_tokens(None), [])

    def test_empty_list_makes_no_query(self):
        dao = _asteroid_dao_without_db()
        dao.fetch_all_dict = MagicMock(side_effect=AssertionError("query"))
        self.assertEqual(dao.get_asteroids_by_names([]), [])
        self.assertEqual(dao.get_asteroids_by_names(["", "  "]), [])
        dao.fetch_all_dict.assert_not_called()

    def test_lookup_sql_matches_three_fields_and_deduplicates(self):
        dao = _asteroid_dao_without_db()
        captured = {}

        def fake_fetch(stm):
            captured["sql"] = str(stm.compile(compile_kwargs={"literal_binds": True}))
            row = {
                "name": "Petererwin",
                "number": "1",
                "base_dynclass": "MBA",
                "dynclass": "MBA",
                "alias": "Petererwin",
                "principal_designation": "1990 MG",
            }
            return [row, dict(row)]

        dao.fetch_all_dict = fake_fetch
        rows = dao.get_asteroids_by_names(["Petererwin", "1990 MG"])
        sql = captured["sql"].lower()
        self.assertIn("name", sql)
        self.assertIn("alias", sql)
        self.assertIn("principal_designation", sql)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "Petererwin")
        self.assertEqual(rows[0]["alias"], "Petererwin")
        self.assertEqual(rows[0]["principal_designation"], "1990 MG")


class TestTokenResolution(unittest.TestCase):
    def test_name_wins_over_alias_and_principal(self):
        rows = [
            {
                "name": "Alpha",
                "alias": "Shared",
                "principal_designation": "1990 MG",
            },
            {
                "name": "Shared",
                "alias": "Other",
                "principal_designation": "1991 AA",
            },
        ]
        unresolved, ambiguous = classify_name_tokens(["Shared"], rows)
        self.assertEqual(unresolved, [])
        self.assertEqual(ambiguous, [])

    def test_unresolved_and_ambiguous_lists(self):
        rows = [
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
        ]
        unresolved, ambiguous = classify_name_tokens(["Missing", "Dup", "One"], rows)
        self.assertEqual(unresolved, ["Missing"])
        self.assertEqual(ambiguous, ["Dup"])

    def test_log_output_is_capped_and_uses_repr(self):
        tokens = ["tok%02d" % i for i in range(60)]
        tokens[0] = "x" * 80
        lines = format_token_report("Unresolved name tokens", tokens)
        self.assertEqual(lines[0], "Unresolved name tokens count: 60")
        self.assertIn("%r" % ("x" * 64), lines[1])
        self.assertNotIn("tok59", lines[1])
        self.assertEqual(lines[1].count("'"), 100)


class TestBspDirFallback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.inputs = self.root / "inputs"
        self.work = self.root / "work"
        self.inputs.mkdir()
        self.work.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _write_bsp(self, folder, stem):
        path = self.inputs / folder
        path.mkdir()
        (path / ("%s.bsp" % stem)).write_text("bsp")
        (path / "bsp_jpl_info.json").write_text("{}")
        (path / "apmag_and_uncertainties.json").write_text("{}")
        return path

    def test_alias_folder_wins(self):
        alias_dir = self._write_bsp("Petererwin", "Petererwin")
        self._write_bsp("1990MG", "1990MG")
        asteroid = _bare_asteroid(self.inputs, self.work)
        self.assertEqual(asteroid.get_bsp_dir(), alias_dir)

    def test_provisional_folder_used_when_alias_bsp_missing(self):
        prov_dir = self._write_bsp("1990MG", "1990MG")
        asteroid = _bare_asteroid(self.inputs, self.work)
        self.assertEqual(asteroid.get_bsp_dir(), prov_dir)
        self.assertFalse((self.inputs / "Petererwin").exists())

    def test_neither_folder_creates_nothing(self):
        asteroid = _bare_asteroid(self.inputs, self.work)
        result = asteroid.get_bsp_dir()
        self.assertEqual(result, self.inputs / "Petererwin")
        self.assertFalse(result.exists())
        self.assertEqual(list(self.inputs.iterdir()), [])

    def test_invalid_provisional_values_do_not_fallback(self):
        self._write_bsp("1990MG", "1990MG")
        for prov in (None, "", ".", "..", "Petererwin"):
            asteroid = _bare_asteroid(self.inputs, self.work, prov=prov)
            result = asteroid.get_bsp_dir()
            self.assertEqual(result, self.inputs / "Petererwin")
            self.assertFalse(result.exists())

    def test_copy_renames_provisional_bsp_to_alias(self):
        self._write_bsp("1990MG", "1990MG")
        asteroid = _bare_asteroid(self.inputs, self.work)
        asteroid.bsp_jpl = {"filename": "1990MG.bsp"}
        written = {}

        def fake_write():
            written["filename"] = asteroid.bsp_jpl["filename"]

        asteroid.write_asteroid_json = fake_write
        asteroid.copy_bsp_to_workdir()
        self.assertTrue((self.work / "Petererwin.bsp").is_file())
        self.assertFalse((self.work / "1990MG.bsp").exists())
        self.assertTrue((self.work / "bsp_jpl_info.json").is_file())
        self.assertEqual(asteroid.bsp_jpl["filename"], "Petererwin.bsp")
        self.assertEqual(written["filename"], "Petererwin.bsp")


class TestTempTableDrop(unittest.TestCase):
    def _dao(self):
        dao = OccultationDao.__new__(OccultationDao)
        dao.tbl = type(
            "Tbl",
            (),
            {
                "columns": [
                    _Col("hash_id"),
                    _Col("name"),
                    _Col("created_at"),
                    _Col("updated_at"),
                ]
            },
        )()
        dao._copy_dataframe_to_temp_table = MagicMock()
        dao._upsert_from_temp_table = MagicMock(return_value=1)
        return dao

    def test_requires_open_transaction(self):
        dao = self._dao()
        conn = MagicMock()
        conn.in_transaction.return_value = False
        df = pd.DataFrame({"hash_id": ["h1"], "name": ["Petererwin"]})
        with self.assertRaises(RuntimeError):
            dao.upinsert_occultations_copy_staging(df, conn)
        conn.execute.assert_not_called()

    def test_create_temp_table_on_commit_drop(self):
        dao = self._dao()
        conn = MagicMock()
        conn.in_transaction.return_value = True
        df = pd.DataFrame({"hash_id": ["h1"], "name": ["Petererwin"]})
        dao.upinsert_occultations_copy_staging(df, conn)
        sql = str(conn.execute.call_args[0][0])
        self.assertIn("ON COMMIT DROP", sql)
        self.assertIn("CREATE TEMP TABLE", sql)


if __name__ == "__main__":
    unittest.main()
