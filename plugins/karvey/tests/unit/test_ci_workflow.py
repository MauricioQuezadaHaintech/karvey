"""The CI workflow `.github/workflows/lint.yml` (architecture §1.11) selects real work, once (F-36, F-37).

Read as text: no YAML parser in the standard library, and the checks only need the ``run:`` lines.
"""
import re
import subprocess
import sys
import unittest

import _path

WORKFLOW = _path.REPO_ROOT / ".github" / "workflows" / "lint.yml"
RUN_TABLES = _path.PLUGIN_ROOT / "tests" / "hooks" / "run_tables.py"


def jobs():
    """``{job: text}`` of the workflow's jobs."""
    text = WORKFLOW.read_text(encoding="utf-8")
    body = text.split("\njobs:\n", 1)[1]
    out, cur = {}, None
    for line in body.splitlines():
        m = re.match(r"^  ([\w-]+):\s*$", line)
        if m:
            cur = m.group(1)
            out[cur] = ""
        elif cur:
            out[cur] += line + "\n"
    return out


@unittest.skipUnless(WORKFLOW.is_file(), "not this repository")
class WindowsAdvisory(unittest.TestCase):
    def setUp(self):
        self.job = jobs()["windows-advisory"]

    def test_stays_advisory(self):
        self.assertIn("continue-on-error: true", self.job)

    def test_every_tag_selection_selects_cases(self):
        tags = re.findall(r"run_tables\.py[^\n]*--tag\s+([\w-]+)", self.job)
        self.assertTrue(tags, "the job runs no guard-table selection")
        for tag in tags:
            with self.subTest(tag=tag):
                p = subprocess.run([sys.executable, str(RUN_TABLES), "--tag", tag], capture_output=True, text=True,
                                   timeout=300)
                self.assertNotIn("no case selected", p.stdout)
                self.assertRegex(p.stdout, r"guard tables: [1-9]\d* cases")

    def test_runs_the_path_translation_unit_tests(self):
        for mod in ("test_paths", "test_hookio", "test_atomicio"):
            self.assertIn(mod, self.job)
            self.assertTrue((_path.UNIT_DIR / (mod + ".py")).is_file())


@unittest.skipUnless(WORKFLOW.is_file(), "not this repository")
class TablesRunOnce(unittest.TestCase):
    """F-37: test-hooks.sh runs every guard table unless KARVEY_SKIP_TABLES=1; the tests job already runs
    run_tables.py (with junit), so the test-hooks.sh step must skip them."""

    def test_test_hooks_step_skips_the_tables_when_run_tables_runs(self):
        job = jobs()["tests"]
        self.assertIn("run_tables.py --junit", job)
        steps = re.split(r"\n      - ", job)
        hooks = [s for s in steps if s.startswith("run: bash") and "test-hooks.sh" in s]
        self.assertEqual(len(hooks), 1, hooks)
        self.assertRegex(hooks[0], r"KARVEY_SKIP_TABLES:\s*'?1'?")

    def test_test_hooks_honours_the_switch(self):
        text = (_path.PLUGIN_ROOT / "hooks" / "tests" / "test-hooks.sh").read_text(encoding="utf-8")
        self.assertIn('"${KARVEY_SKIP_TABLES:-}" != "1"', text)



@unittest.skipUnless(WORKFLOW.is_file(), "not this repository")
class MinimumPython(unittest.TestCase):
    """BUG-171: the plugin promises python >= 3.9, and the tests job must still be able to install it."""

    def setUp(self):
        self.job = jobs()["tests"]

    def test_the_minimum_python_is_in_the_matrix(self):
        self.assertRegex(self.job, r"python:\s*\[[^\]]*'3\.9'")

    def test_linux_runs_on_a_pinned_image_that_has_it(self):
        # ubuntu-latest moved to 26.04, for which setup-python ships no 3.9: the job failed to start
        os_line = re.search(r"os:\s*\[([^\]]*)\]", self.job).group(1)
        self.assertNotIn("ubuntu-latest", os_line)
        self.assertRegex(os_line, r"ubuntu-2[24]\.04")


WORKFLOWS = _path.REPO_ROOT / ".github" / "workflows"


@unittest.skipUnless(WORKFLOW.is_file(), "not this repository")
class PinnedActions(unittest.TestCase):
    """Every action of every workflow is pinned by a full commit SHA (QA of BUG-172: no floating tag)."""

    def test_every_uses_is_a_full_sha(self):
        files = sorted(WORKFLOWS.glob("*.yml"))
        self.assertTrue(files)
        found = 0
        for wf in files:
            for line in wf.read_text(encoding="utf-8").splitlines():
                m = re.match(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)", line)
                if not m or m.group(1).startswith("./"):
                    continue
                found += 1
                with self.subTest(workflow=wf.name, uses=m.group(1)):
                    self.assertRegex(m.group(1), r"@[0-9a-f]{40}$")
        self.assertGreater(found, 0, "no action found: the parser no longer matches the workflows")



@unittest.skipUnless(WORKFLOW.is_file(), "not this repository")
class NoPullRequestTarget(unittest.TestCase):
    """BUG-172: since 2026-12-02 GitHub blocks pull_request_target by default on public repositories (the run ends in
    startup_failure with no job). No workflow relies on it; closing external PRs runs on a schedule."""

    def test_no_workflow_uses_pull_request_target(self):
        files = sorted(WORKFLOWS.glob("*.y*ml"))
        self.assertTrue(files)
        for wf in files:
            with self.subTest(workflow=wf.name):
                # block form (`pull_request_target:`), inline (`on: pull_request_target`) and list (`[..., pull_request_target]`)
                self.assertNotRegex(wf.read_text(encoding="utf-8"), r"(?m)^[^#\n]*\bpull_request_target\b")

    def test_external_prs_are_closed_on_a_schedule(self):
        text = (WORKFLOWS / "close-external-prs.yml").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^\s*schedule:\s*$")
        # BUG-172 reopened: the schedule never fired; the CI workflow's completion triggers the close too
        self.assertRegex(text, r"(?m)^\s*workflow_run:\s*$")
        self.assertIn('workflows: ["Plugin lint and tests"]', text)
        lint_name = re.search(r"(?m)^name:\s*(.+)$", WORKFLOW.read_text(encoding="utf-8")).group(1).strip()
        self.assertEqual(lint_name, "Plugin lint and tests")  # the trigger names that workflow exactly
        # runs are serialized, never cancelled mid-way, so the next run sees the previous run's marker
        self.assertRegex(text, r"(?m)^concurrency:\s*\n\s+group:\s*close-external-prs\s*\n\s+cancel-in-progress:\s*false")
        self.assertRegex(text, r'cron:\s*"[^"]+"')
        self.assertIn('"OWNER", "MEMBER", "COLLABORATOR"', text)

    def test_a_pr_is_commented_once_and_one_failure_does_not_stop_the_rest(self):
        text = (WORKFLOWS / "close-external-prs.yml").read_text(encoding="utf-8")
        self.assertIn("<!-- karvey-close-external-pr -->", text)  # the comment is posted once, then only closed
        self.assertIn('"keep-open"', text)  # the owner can keep an external PR open
        self.assertRegex(text, r"try \{[\s\S]*catch \(err\)")


if __name__ == "__main__":
    unittest.main()

