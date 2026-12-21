"""BUG-173: the docs-only lane of the prod-gate (``multi-agent.md`` §8).

The method sends an archive PR (``karvey-archive`` step 8) and any other PR that touches only documentation through
the docs-only lane: light CI, no deploy, no production approval. The prod-gate never implemented the lane: it looked
for the change being released, found none on ``chore/archive-<id>`` (the folder had moved under ``archive/``) and
blocked. PRs #26, #29, #37, #39 and #41 had to be merged by the owner, and the benchmark of 2026-12-16 spent 42 % of
its exchanges on that deadlock. Now a PR whose diff against ``origin/<production>`` is only ``docs/**`` and root
``*.md`` passes; anything else keeps the normal gate."""
import os
import unittest

import _path  # noqa: F401
import _gitrepo as g
from _prodgate import World
from _state import run_json


class DocsOnlyLane(World):
    def setUp(self):
        super().setUp()
        self.web = self.clone("app-web", changes={"feat-a": {}})

    def branch(self, name):
        g.run(["checkout", "-q", "-b", name], self.web)

    def archive(self):
        self.branch("chore/archive-feat-a")
        src = self.web / "docs/spec/changes/feat-a"
        dst = self.web / "docs/spec/changes/archive/2026-12-21-feat-a"
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.rename(str(src), str(dst))
        g.write(self.web, "docs/spec/changes/archive/2026-12-21-feat-a/IMPLEMENTED", "")
        g.write(self.web, "CHANGELOG.md", "## [1.0.0]\n")

    def merge(self, head, extra=""):
        g.commit_all(self.web, "docs")
        sha = self.head(self.web)
        self.gh_pr("main", head, sha, title="docs: archive")
        return self.run_gate("gh pr merge 12 --merge" + extra, self.web), sha

    def test_the_archive_pr_passes_without_a_production_approval(self):
        self.archive()
        res, sha = self.merge("chore/archive-feat-a")
        self.assertAllow(res, "docs-only lane into main")
        self.assertIn(sha[:12], res[1])

    def test_a_docs_only_pr_with_no_change_passes(self):
        self.branch("chore/day-close")
        g.write(self.web, "docs/spec/agent/board.md", "board\n")
        g.write(self.web, "README.md", "readme\n")
        res, _ = self.merge("chore/day-close")
        self.assertAllow(res, "docs-only lane")

    def test_code_in_the_archive_pr_keeps_the_normal_gate(self):
        self.archive()
        g.write(self.web, "src/app.py", "x = 1\n")
        res, _ = self.merge("chore/archive-feat-a")
        self.assertBlock(res, "prod-gate BLOCK")

    def test_a_markdown_file_outside_docs_is_not_documentation(self):
        self.branch("chore/skill-text")
        g.write(self.web, "plugins/tool/skills/x/SKILL.md", "behaviour\n")
        res, _ = self.merge("chore/skill-text")
        self.assertBlock(res, "prod-gate BLOCK")

    def test_a_head_commit_that_is_not_here_keeps_the_normal_gate(self):
        self.gh_pr("main", "chore/day-close", "f" * 40, title="docs")
        self.assertBlock(self.run_gate("gh pr merge 12 --merge", self.web), "prod-gate BLOCK")

    def test_a_deferred_merge_not_bound_to_the_commit_keeps_the_normal_gate(self):
        self.archive()
        res, _ = self.merge("chore/archive-feat-a", extra=" --auto")
        self.assertBlock(res, "prod-gate BLOCK")

    def test_a_deferred_merge_bound_to_the_commit_passes(self):
        self.archive()
        g.commit_all(self.web, "docs")
        sha = self.head(self.web)
        self.gh_pr("main", "chore/archive-feat-a", sha, title="docs: archive")
        self.assertAllow(self.run_gate("gh pr merge 12 --merge --auto --match-head-commit %s" % sha, self.web),
                         "docs-only lane")


class QaPassOnAnArchivedChange(World):
    """BUG-173: ``qa-pass`` accepts the review under the archived folder of the change."""

    def test_the_review_under_the_archived_folder_is_recorded(self):
        root = self.clone("app-arch")
        d = "docs/spec/changes/archive/2026-12-21-feat-a"
        g.write(root, d + "/spec.json", {"change_id": "feat-a", "phase": "archived"})
        g.commit_all(root, "archived")
        sha = self.head(root)
        g.write(root, d + "/qa/REVISION_PR_1.md",
                "- Reviewed commit: `%s`\n- Open blocking findings (critical/high): 0\n" % sha)
        c, env = run_json("qa-pass", "feat-a", "--sha", sha, "--review", d + "/qa/REVISION_PR_1.md", cwd=root)
        self.assertEqual(c, 0, env)
        self.assertEqual(env["result"]["qa"]["review"], d + "/qa/REVISION_PR_1.md")


if __name__ == "__main__":
    unittest.main()
