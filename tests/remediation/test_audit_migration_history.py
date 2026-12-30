"""The hosted version map applies only to reviewed SQL. No remote connections."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import acs_migration_plan as history


class MigrationHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        shutil.copy(history.SUPABASE / "migration-history.csv", self.base)
        shutil.copytree(history.SUPABASE / "migrations", self.base / "migrations")

    def test_replay_names_are_unique_and_files_are_identical(self):
        plan = history.validate(self.base)
        versions = [name[:14] for _, name in plan]
        self.assertEqual(versions, sorted(set(versions)))
        self.assertEqual(len(plan), len(list((self.base / "migrations").glob("*.sql"))))
        self.assertEqual(versions[history.BASELINE_SIZE - 1], "20261225220412")
        self.assertEqual(sum(source.name != target for source, target in plan), 47)
        stage = self.base / "comparison"
        history.stage(plan, stage)
        for source, target in plan:
            self.assertEqual((stage / target).read_bytes(), source.read_bytes())
        with self.assertRaises(FileExistsError):
            history.stage(plan, stage)

    def test_missing_or_modified_historical_sql_is_rejected(self):
        first = history.validate(self.base)[0][0]
        first.write_text("select 1;", encoding="utf-8")
        with self.assertRaises(ValueError):
            history.validate(self.base)
        first.unlink()
        with self.assertRaises(ValueError):
            history.validate(self.base)

    def test_future_versions_must_be_unique_ordered_and_real_timestamps(self):
        for filename in ("20260913_more.sql", "20261225220412_collision.sql",
                         "20271227129900_bad_time.sql", "20271227120000_acs_plan_store_v2.sql",
                         "20261228190000_another.sql"):
            with self.subTest(filename=filename):
                new = self.base / "migrations" / filename
                new.write_text("select 1;", encoding="utf-8")
                with self.assertRaises(ValueError):
                    history.validate(self.base)
                new.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
