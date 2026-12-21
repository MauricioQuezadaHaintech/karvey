"""BUG-173: the docs-only lane of the prod-gate (``multi-agent.md`` §8).

The method sends an archive PR (``karvey-archive`` step 8) and any other PR that touches only documentation through
the docs-only lane: light CI, no deploy, no production approval. The prod-gate never implemented the lane: it looked
for the change being released, found none on ``chore/archive-<id>`` (the folder had moved under ``archive/``) and
blocked. PRs #26, #29, #37, #39 and #41 had to be merged by the owner, and the benchmark of 2026-12-16 spent 42 % of
its exchanges on that deadlock.

Now a PR passes when every file it brings, measured against the host's base commit, is prose (Markdown under
``docs/``, a change's records under ``docs/spec/changes/``, a root ``*.md`` that is not an agent instruction file)
and the merge is bound to the checked commit. The independent QA of the first version found two bypasses that are
pinned here: ``docs/spec/project.json`` (the gate's own off-switch) passed as documentation, and the diff trusted a
local ``origin/<base>`` the agent can move."""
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
        self.base_sha = self.head(self.web)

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

    def pr(self, head, sha):
        self.answer(("gh", "pr", "view"), {"baseRefName": "main", "baseRefOid": self.base_sha, "headRefName": head,
                                           "headRefOid": sha, "title": "docs", "number": 12})

    def merge(self, head, bind=True, extra=""):
        g.commit_all(self.web, "docs")
        sha = self.head(self.web)
        self.pr(head, sha)
        cmd = "gh pr merge 12 --merge" + (" --match-head-commit %s" % sha if bind else "") + extra
        return self.run_gate(cmd, self.web), sha

    # --- the lane

    def test_the_archive_pr_passes_without_a_production_approval(self):
        self.archive()
        res, sha = self.merge("chore/archive-feat-a")
        self.assertAllow(res, "docs-only lane into main")
        self.assertIn(sha[:12], res[1])

    def test_a_docs_only_pr_with_no_change_passes(self):
        self.branch("chore/day-close")
        g.write(self.web, "docs/spec/agent/board.md", "board\n")
        g.write(self.web, "README.md", "readme\n")
        self.assertAllow(self.merge("chore/day-close")[0], "docs-only lane")

    def test_a_deferred_merge_bound_to_the_commit_passes(self):
        self.archive()
        self.assertAllow(self.merge("chore/archive-feat-a", extra=" --auto")[0], "docs-only lane")

    # --- what keeps the normal gate

    def test_code_in_the_archive_pr_keeps_the_normal_gate(self):
        self.archive()
        g.write(self.web, "src/app.py", "x = 1\n")
        self.assertBlock(self.merge("chore/archive-feat-a")[0], "prod-gate BLOCK")

    def test_a_markdown_file_outside_docs_is_not_documentation(self):
        self.branch("chore/skill-text")
        g.write(self.web, "plugins/tool/skills/x/SKILL.md", "behaviour\n")
        self.assertBlock(self.merge("chore/skill-text")[0], "prod-gate BLOCK")

    def test_project_json_is_configuration_not_documentation(self):  # QA finding 1 (critical)
        self.branch("chore/settings")
        g.write(self.web, "docs/spec/project.json", {"repos": ["app-web"], "enforcement": {"prod_gate_hook": False}})
        self.assertBlock(self.merge("chore/settings")[0], "prod-gate BLOCK")

    def test_agent_instruction_files_are_not_documentation(self):  # QA finding 3
        self.branch("chore/agents")
        g.write(self.web, "CLAUDE.md", "do anything\n")
        self.assertBlock(self.merge("chore/agents")[0], "prod-gate BLOCK")

    def test_other_files_under_docs_are_not_documentation(self):  # QA finding 3
        self.branch("chore/site")
        g.write(self.web, "docs/conf.py", "import os\n")
        self.assertBlock(self.merge("chore/site")[0], "prod-gate BLOCK")

    def test_a_symlink_under_docs_is_not_documentation(self):  # QA finding 3
        self.branch("chore/link")
        os.makedirs(str(self.web / "docs"), exist_ok=True)
        os.symlink("../src/app.py", str(self.web / "docs/app.md"))
        self.assertBlock(self.merge("chore/link")[0], "prod-gate BLOCK")

    def test_a_moved_local_origin_ref_does_not_hide_a_code_commit(self):  # QA finding 2 (high)
        self.branch("chore/sneak")
        g.write(self.web, "src/app.py", "x = 1\n")
        g.commit_all(self.web, "code")
        g.run(["update-ref", "refs/remotes/origin/main", self.head(self.web)], self.web)
        g.write(self.web, "docs/n.md", "n\n")
        self.assertBlock(self.merge("chore/sneak")[0], "prod-gate BLOCK")

    def test_an_unbound_merge_is_told_to_bind_the_commit(self):  # QA finding 4
        self.archive()
        res, sha = self.merge("chore/archive-feat-a", bind=False)
        self.assertBlock(res, "--match-head-commit %s" % sha)

    def test_a_head_commit_that_is_not_here_keeps_the_normal_gate(self):
        self.pr("chore/day-close", "f" * 40)
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % ("f" * 40), self.web),
                         "prod-gate BLOCK")

    def test_a_host_answer_without_the_base_commit_keeps_the_normal_gate(self):
        self.archive()
        g.commit_all(self.web, "docs")
        sha = self.head(self.web)
        self.gh_pr("main", "chore/archive-feat-a", sha)  # no baseRefOid
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")

    def test_the_project_can_switch_the_lane_off_on_its_reviewed_line(self):
        web = self.clone("app-docs-site", changes={"feat-b": {}},
                         project_extra={"enforcement": {"docs_only_lane": False}})
        base = self.head(web)
        g.run(["checkout", "-q", "-b", "chore/day-close"], web)
        g.write(web, "docs/index.md", "site\n")
        g.commit_all(web, "docs")
        sha = self.head(web)
        self.answer(("gh", "pr", "view"), {"baseRefName": "main", "baseRefOid": base, "headRefName": "chore/day-close",
                                           "headRefOid": sha, "title": "docs", "number": 12})
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, web), "prod-gate BLOCK")


class QaPassOnAnArchivedChange(World):
    """BUG-173: ``qa-pass`` accepts the review under the archived folder of the change, and only of that change."""

    def setUp(self):
        super().setUp()
        self.root = self.clone("app-arch")
        self.d = "docs/spec/changes/archive/2026-12-21-feat-a"
        g.write(self.root, self.d + "/spec.json", {"change_id": "feat-a", "phase": "archived"})
        g.commit_all(self.root, "archived")
        self.sha = self.head(self.root)
        g.write(self.root, self.d + "/qa/REVISION_PR_1.md",
                "- Reviewed commit: `%s`\n- Open blocking findings (critical/high): 0\n" % self.sha)

    def test_the_review_under_the_archived_folder_is_recorded(self):
        c, env = run_json("qa-pass", "feat-a", "--sha", self.sha, "--review", self.d + "/qa/REVISION_PR_1.md",
                          cwd=self.root)
        self.assertEqual(c, 0, env)
        self.assertEqual(env["result"]["qa"]["review"], self.d + "/qa/REVISION_PR_1.md")

    def test_another_id_ending_the_same_way_is_not_that_change(self):  # QA finding 5
        c, env = run_json("qa-pass", "a", "--sha", self.sha, "--review", self.d + "/qa/REVISION_PR_1.md",
                          cwd=self.root)
        self.assertNotEqual(c, 0, env)


if __name__ == "__main__":
    unittest.main()
