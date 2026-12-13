"""BUG-169: a functional re-run of the guard tables nested in another suite does not fail on the 1 s case limit.

The 1 s per-case limit is a speed check owned by the dedicated tables step of the CI. LegacyShims re-ran the tables
from inside the unit suite on a shared runner and failed main on 1.03 s (pg-31-destructive, Python 3.9).
"""
import importlib.util
import subprocess
import sys
import unittest

import _path

RUN_TABLES = _path.TESTS_DIR / "hooks" / "run_tables.py"
UPGRADE_TEST = _path.TESTS_DIR / "unit" / "test_upgrade_steps.py"


def load_run_tables():
    spec = importlib.util.spec_from_file_location("karvey_run_tables_bug169", str(RUN_TABLES))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TimeLimit(unittest.TestCase):
    def setUp(self):
        self.rt = load_run_tables()

    def problems(self, duration):
        return self.rt.assert_expect({"decision": "allow"}, 0, "", "", False, duration, [])

    def test_the_limit_still_applies_by_default(self):
        self.assertTrue(self.rt.CHECK_TIME)
        self.assertTrue(any("took" in p for p in self.problems(1.03)))
        self.assertEqual(self.problems(0.10), [])

    def test_no_time_limit_checks_behaviour_only(self):
        self.rt.CHECK_TIME = False
        self.assertEqual(self.problems(1.03), [])

    def test_the_flag_is_accepted_on_the_command_line(self):
        cp = subprocess.run([sys.executable, str(RUN_TABLES), "--help"], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(cp.returncode, 0)
        self.assertIn("--no-time-limit", cp.stdout.decode())

    def test_every_nested_rerun_in_the_unit_suite_uses_it(self):
        # QA-1 of 3.13.5: any unit test that re-runs the tables checks behaviour only
        for path in sorted((_path.TESTS_DIR / "unit").glob("test_*.py")):
            src = path.read_text(encoding="utf-8")
            if path.name == "test_tables_time_limit.py":
                continue
            # an invocation is the runner's path as the 2nd item of a subprocess argument list: `"run_tables.py"),`
            for i in [k for k in range(len(src)) if src.startswith('"run_tables.py"),', k)]:
                call = src[i:src.find("]", i)]
                with self.subTest(file=path.name):
                    self.assertIn('"--no-time-limit"', call)

    def test_the_nested_rerun_in_legacy_shims_uses_it(self):
        src = UPGRADE_TEST.read_text(encoding="utf-8")
        start = src.index("def test_the_guard_tables_still_pass")
        body = src[start:src.index("\n\n\n", start)]
        self.assertIn('"--no-time-limit"', body)


if __name__ == "__main__":
    unittest.main()
