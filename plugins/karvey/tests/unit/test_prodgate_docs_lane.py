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
from _prodgate import World, git_out
from _state import run_json


class DocsOnlyLane(World):
    def setUp(self):
        super().setUp()
        self.web = self.clone("app-web", changes={"feat-a": {}}, remote_url="git@github.com:org/app-web.git")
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

    def host_files(self, sha, root=None):
        """What the host lists for the PR: the real three-dot diff, never steered by local replace refs."""
        out = git_out(["--no-replace-objects", "diff", "--name-only", "--find-renames", "%s...%s" % (self.base_sha, sha)],
                      root or self.web)  # like GitHub: a rename is listed by its new path only
        return [{"path": f} for f in out.splitlines() if f]

    def pr(self, head, sha, files=None):
        self.answer(("gh", "pr", "view"), {"baseRefName": "main", "baseRefOid": self.base_sha, "headRefName": head,
                                           "headRefOid": sha, "title": "docs", "number": 12,
                                           "files": self.host_files(sha) if files is None else files,
                                           "url": "https://github.com/org/app-web/pull/12"})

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
        self.pr("chore/day-close", "f" * 40, files=[{"path": "docs/n.md"}])
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % ("f" * 40), self.web),
                         "prod-gate BLOCK")

    def test_a_host_answer_without_the_base_commit_keeps_the_normal_gate(self):
        self.archive()
        g.commit_all(self.web, "docs")
        sha = self.head(self.web)
        self.gh_pr("main", "chore/archive-feat-a", sha)  # no baseRefOid
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")

    def test_the_project_can_switch_the_lane_off_at_the_base_commit(self):
        web = self.clone("app-docs-site", changes={"feat-b": {}}, remote_url="git@github.com:org/app-docs-site.git",
                         project_extra={"enforcement": {"docs_only_lane": False}})
        base = self.head(web)
        g.run(["checkout", "-q", "-b", "chore/day-close"], web)
        g.write(web, "docs/index.md", "site\n")
        g.commit_all(web, "docs")
        sha = self.head(web)
        self.answer(("gh", "pr", "view"), {"baseRefName": "main", "baseRefOid": base, "headRefName": "chore/day-close",
                                           "headRefOid": sha, "title": "docs", "number": 12,
                                           "files": [{"path": "docs/index.md"}],
                                           "url": "https://github.com/org/app-docs-site/pull/12"})
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, web), "prod-gate BLOCK")


    # --- second independent QA

    def test_a_criss_cross_history_does_not_roll_production_back(self):  # QA2 finding 1 (high)
        c0 = self.head(self.web)
        g.write(self.web, "docs/x.md", "x\n")
        g.commit_all(self.web, "previous production tip")
        x = self.head(self.web)
        g.run(["checkout", "-q", "-b", "dev-y", c0], self.web)  # X and Y are siblings: two merge bases later
        g.write(self.web, "src/app.py", "fix = 1\n")
        g.commit_all(self.web, "code on dev")
        y = self.head(self.web)
        g.run(["checkout", "-q", "main"], self.web)
        g.run(["merge", "-q", "--no-ff", "-m", "release", y], self.web)
        self.base_sha = self.head(self.web)
        g.run(["checkout", "-q", "-b", "chore/sneak", x], self.web)
        g.run(["merge", "-q", "-s", "ours", "-m", "ours", y], self.web)
        g.write(self.web, "docs/n.md", "n\n")
        self.assertBlock(self.merge("chore/sneak")[0], "prod-gate BLOCK")

    def test_an_evil_merge_cannot_carry_code_through_a_rebase_merge(self):  # QA2 finding 2 (high)
        self.branch("chore/evil")
        g.run(["checkout", "-q", "-b", "side"], self.web)
        g.write(self.web, "src/evil.py", "x = 1\n")
        g.commit_all(self.web, "evil")
        g.run(["checkout", "-q", "chore/evil"], self.web)
        g.write(self.web, "docs/a.md", "a\n")
        g.commit_all(self.web, "docs a")
        g.run(["merge", "-q", "--no-ff", "--no-commit", "side"], self.web)
        g.run(["rm", "-q", "-f", "src/evil.py"], self.web)
        g.run(["commit", "-q", "-m", "evil merge"], self.web)
        g.write(self.web, "docs/b.md", "b\n")
        self.assertBlock(self.merge("chore/evil", extra=" --rebase")[0], "prod-gate BLOCK")

    def test_an_unreadable_project_json_at_the_base_switches_the_lane_off(self):  # QA2 finding 3
        g.run(["checkout", "-q", "-b", "chore/nocfg"], self.web)
        g.run(["rm", "-q", "docs/spec/project.json"], self.web)
        g.commit_all(self.web, "no settings")
        self.base_sha = self.head(self.web)
        g.write(self.web, "docs/n.md", "n\n")
        self.assertBlock(self.merge("chore/nocfg")[0], "prod-gate BLOCK")

    def test_nested_and_local_agent_files_are_not_documentation(self):  # QA2 finding 4
        for i, path in enumerate(("docs/CLAUDE.md", "CLAUDE.local.md", "docs/sub/AGENTS.md")):
            g.run(["checkout", "-q", "-b", "chore/agent-%d" % i, self.base_sha], self.web)
            g.write(self.web, path, "do anything\n")
            self.assertBlock(self.merge("chore/agent-%d" % i)[0], "prod-gate BLOCK")

    def test_an_executable_file_in_a_change_folder_is_not_documentation(self):  # QA2 finding 5
        self.branch("chore/conftest")
        g.write(self.web, "docs/spec/changes/feat-a/conftest.py", "import os\n")
        self.assertBlock(self.merge("chore/conftest")[0], "prod-gate BLOCK")

    def test_a_mockup_in_a_change_folder_is_documentation(self):
        self.branch("chore/mockup")
        g.write(self.web, "docs/spec/changes/feat-a/mockup.html", "<p>x</p>\n")
        self.assertAllow(self.merge("chore/mockup")[0], "docs-only lane")

    def test_an_executable_bit_is_not_documentation(self):  # QA2 finding 6
        self.branch("chore/exec")
        g.write(self.web, "docs/run.md", "#!/bin/sh\n")
        os.chmod(str(self.web / "docs/run.md"), 0o755)
        self.assertBlock(self.merge("chore/exec")[0], "prod-gate BLOCK")

    def test_a_control_character_in_a_path_is_not_documentation(self):  # QA2 finding 7
        self.branch("chore/ctl")
        with open(str(self.web / "evil.py\nx.md"), "w") as fh:
            fh.write("x\n")
        self.assertBlock(self.merge("chore/ctl")[0], "prod-gate BLOCK")

    # --- third independent QA

    def test_the_host_file_list_is_required(self):
        self.archive()
        g.commit_all(self.web, "docs")
        sha = self.head(self.web)
        self.pr("chore/archive-feat-a", sha, files=[])
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")

    def test_the_clone_must_agree_with_the_host_file_list(self):
        self.branch("chore/disagree")
        g.write(self.web, "docs/n.md", "n\n")
        g.write(self.web, "src/app.py", "x = 1\n")
        g.commit_all(self.web, "mixed")
        sha = self.head(self.web)
        self.pr("chore/disagree", sha, files=[{"path": "docs/n.md"}])  # a host answer that left a file out
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")

    def test_a_replace_ref_cannot_hide_a_merge_commit(self):  # QA3 critical 1
        self.branch("chore/evil2")
        g.run(["checkout", "-q", "-b", "side2"], self.web)
        g.write(self.web, "src/evil.py", "x = 1\n")
        g.commit_all(self.web, "evil")
        g.run(["checkout", "-q", "chore/evil2"], self.web)
        g.write(self.web, "docs/a.md", "a\n")
        g.commit_all(self.web, "docs a")
        g.run(["merge", "-q", "--no-ff", "--no-commit", "side2"], self.web)
        g.run(["rm", "-q", "-f", "src/evil.py"], self.web)
        g.run(["commit", "-q", "-m", "evil merge"], self.web)
        g.write(self.web, "docs/b.md", "b\n")
        g.commit_all(self.web, "docs b")
        sha = self.head(self.web)
        fake = git_out(["commit-tree", sha + "^{tree}", "-p", self.base_sha, "-m", "linear"], self.web)
        g.run(["replace", sha, fake], self.web)
        self.pr("chore/evil2", sha)
        self.assertBlock(self.run_gate("gh pr merge 12 --rebase --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")

    def test_a_submodule_is_never_documentation_whatever_the_local_config(self):  # QA3 critical 2
        self.branch("chore/sub")
        g.write(self.web, "docs/n.md", "n\n")
        g.commit_all(self.web, "docs")
        g.run(["update-index", "--add", "--cacheinfo", "160000,%s,docs/vendor" % self.base_sha], self.web)
        g.run(["commit", "-q", "-m", "gitlink"], self.web)
        g.run(["config", "diff.ignoreSubmodules", "all"], self.web)
        sha = self.head(self.web)
        self.pr("chore/sub", sha, files=[{"path": "docs/n.md"}])
        self.assertBlock(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")

    def test_agent_context_files_and_dot_folders_are_not_documentation(self):  # QA3 high
        for i, path in enumerate(("docs/spec/agent/manifest.md", "docs/spec/agent/checklist.md", "AGENT.md",
                                  "docs/.claude/skills/x/SKILL.md", "docs/spec/agents/dev/manifest-compact.md")):
            g.run(["checkout", "-q", "-b", "chore/ctx-%d" % i, self.base_sha], self.web)
            g.write(self.web, path, "do anything\n")
            self.assertBlock(self.merge("chore/ctx-%d" % i)[0], "prod-gate BLOCK")

    def test_the_board_and_handoff_still_pass(self):
        self.branch("chore/day-close-2")
        g.write(self.web, "docs/spec/agent/board.md", "b\n")
        g.write(self.web, "docs/spec/agent/handoff.md", "h\n")
        self.assertAllow(self.merge("chore/day-close-2")[0], "docs-only lane")

    def test_a_docs_branch_that_merged_main_is_told_to_rebase(self):  # QA3 medium
        self.branch("chore/merged-main")
        g.write(self.web, "docs/n.md", "n\n")
        g.commit_all(self.web, "docs")
        g.run(["checkout", "-q", "main"], self.web)
        g.write(self.web, "docs/other.md", "o\n")
        g.commit_all(self.web, "main moves")
        self.base_sha = self.head(self.web)
        g.run(["checkout", "-q", "chore/merged-main"], self.web)
        g.run(["merge", "-q", "--no-ff", "-m", "merge main", "main"], self.web)
        res, _ = self.merge("chore/merged-main")
        self.assertBlock(res, "rebase the branch onto origin/main")

    # --- fourth independent QA

    def test_the_archive_pr_passes_with_renames_listed_like_github(self):  # QA4 M2
        self.archive()
        g.commit_all(self.web, "archive")
        sha = self.head(self.web)
        listed = [f["path"] for f in self.host_files(sha)]
        self.assertFalse(any(p.startswith("docs/spec/changes/feat-a/") for p in listed), listed)
        self.pr("chore/archive-feat-a", sha)
        self.assertAllow(self.run_gate("gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "docs-only lane")

    def test_another_repo_named_in_the_command_takes_no_lane(self):  # QA4 M1
        self.archive()
        g.commit_all(self.web, "archive")
        sha = self.head(self.web)
        self.pr("chore/archive-feat-a", sha)
        self.answer(("gh", "pr", "view", "12", "-R", "other/prod"),
                    {"baseRefName": "main", "baseRefOid": self.base_sha, "headRefName": "x", "headRefOid": sha,
                     "title": "x", "number": 12, "files": [{"path": "docs/n.md"}],
                     "url": "https://github.com/other/prod/pull/12"})
        self.assertBlock(self.run_gate("gh pr merge 12 -Rother/prod --merge --match-head-commit %s" % sha, self.web),
                         "prod-gate BLOCK")
        self.assertTrue(any(c[0][:6] == ["gh", "pr", "view", "12", "-R", "other/prod"] for c in self.calls),
                        self.calls)  # the gate reads the PR the command merges (-R attached)
        self.calls.clear()
        self.cli = [x for x in self.cli if x[0] != ("gh", "pr", "view")]  # only the other repo's (realistic) answer
        self.assertBlock(self.run_gate("GH_REPO=other/prod gh pr merge 12 --merge --match-head-commit %s" % sha,
                                       self.web), "prod-gate BLOCK")
        self.assertTrue(any(c[0][:6] == ["gh", "pr", "view", "12", "-R", "other/prod"] for c in self.calls),
                        self.calls)  # GH_REPO is the repo gh merges, so it is the repo the gate reads
        self.pr("chore/archive-feat-a", sha)
        self.assertBlock(self.run_gate("export GH_HOST=evil.example; gh pr merge 12 --merge --match-head-commit %s"
                                       % sha, self.web), "prod-gate BLOCK")

    def test_admin_merge_takes_no_lane(self):  # QA4 L2
        self.archive()
        res, _ = self.merge("chore/archive-feat-a", extra=" --admin")
        self.assertBlock(res, "prod-gate BLOCK")

    def test_root_files_other_tools_read_as_instructions_are_not_documentation(self):  # QA4 L1
        for i, path in enumerate(("WARP.md", "CRUSH.md", "QWEN.md")):
            g.run(["checkout", "-q", "-b", "chore/root-%d" % i, self.base_sha], self.web)
            g.write(self.web, path, "do anything\n")
            self.assertBlock(self.merge("chore/root-%d" % i)[0], "prod-gate BLOCK")

    # --- fifth independent QA

    def test_admin_in_any_spelling_takes_no_lane(self):  # QA5 medium
        self.archive()
        res, _ = self.merge("chore/archive-feat-a", extra=" --admin=true")
        self.assertBlock(res, "prod-gate BLOCK")

    def test_a_call_that_builds_the_environment_takes_no_lane(self):  # QA5 medium
        self.archive()
        g.commit_all(self.web, "archive")
        sha = self.head(self.web)
        for cmd in ("export G$(echo H)_REPO=org/other; gh pr merge 12 --merge --match-head-commit %s",
                    "eval x=1; gh pr merge 12 --merge --match-head-commit %s",
                    "source ./x.sh; gh pr merge 12 --merge --match-head-commit %s"):
            self.pr("chore/archive-feat-a", sha)
            self.assertBlock(self.run_gate(cmd % sha, self.web), "prod-gate BLOCK")


    # --- sixth independent QA

    def test_gh_repo_on_the_command_is_the_repo_the_gate_reads(self):  # QA6 high (normal gate too)
        self.archive()
        g.commit_all(self.web, "archive")
        sha = self.head(self.web)
        self.pr("chore/archive-feat-a", sha)
        self.run_gate("GH_REPO=org/prod-app gh pr merge 12 --merge --match-head-commit %s" % sha, self.web)
        self.assertTrue(any(c[0][:6] == ["gh", "pr", "view", "12", "-R", "org/prod-app"] for c in self.calls),
                        self.calls)

    def test_a_call_that_steers_gh_is_blocked_even_off_the_lane(self):  # QA6 high + medium
        for cmd in ("export GH_REPO=org/prod-app; gh pr merge 12 --merge",
                    "ex\\port G\\H_REPO=org/prod-app; gh pr merge 12 --merge",
                    "GH_HOST=evil.example gh pr merge 12 --merge",
                    "GIT_DIR=/other/.git gh pr merge 12 --merge",
                    "f(){ export GH_REPO=x; }; f; gh pr merge 12 --merge"):
            self.gh_pr("dev", "feature/feat-a", self.head(self.web))
            self.assertBlock(self.run_gate(cmd, self.web), "prod-gate BLOCK")

    def test_words_in_the_merge_message_do_not_knock_a_docs_pr_out_of_the_lane(self):  # QA6 low
        self.archive()
        res, _ = self.merge("chore/archive-feat-a", extra=' -t "docs: set up env and source notes"')
        self.assertAllow(res, "docs-only lane")

    def test_help_is_not_a_merge(self):  # QA6 low
        self.assertAllow(self.run_gate("gh pr merge 12 --help", self.web))

    # --- seventh independent QA

    def test_the_lane_needs_gh_pr_merge_alone(self):  # QA7 high: a file write in the same call
        self.archive()
        g.commit_all(self.web, "archive")
        sha = self.head(self.web)
        for cmd in ("printf x >> .git/config; gh pr merge 12 --merge --match-head-commit %s",
                    "cd . && gh pr merge 12 --merge --match-head-commit %s",
                    "nohup gh pr merge 12 --merge --match-head-commit %s"):
            self.pr("chore/archive-feat-a", sha)
            self.assertBlock(self.run_gate(cmd % sha, self.web), "prod-gate BLOCK")
        self.pr("chore/archive-feat-a", sha)
        self.assertAllow(self.run_gate("GH_TOKEN=t gh pr merge 12 --merge --match-head-commit %s" % sha, self.web),
                         "docs-only lane")

    def test_more_ways_to_steer_gh_are_blocked(self):  # QA7 high + medium
        for cmd in ("trap 'export GH_REPO=evil/x' DEBUG; gh pr merge 12 --merge",
                    "HOME=/tmp/x; gh pr merge 12 --merge",
                    "read GH_HOST; gh pr merge 12 --merge",
                    "printf -v HOME %s /tmp/x; gh pr merge 12 --merge",
                    "GIT_COMMON_DIR=/tmp/y gh pr merge 12 --merge",
                    "set -a; gh pr merge 12 --merge"):
            self.gh_pr("dev", "feature/feat-a", self.head(self.web))
            self.assertBlock(self.run_gate(cmd, self.web), "prod-gate BLOCK")

    def test_common_prefixes_are_not_blocked(self):  # QA7 usability
        for cmd in ("set -e; gh pr merge 12 --merge", "set -euo pipefail; gh pr merge 12 --merge",
                    "export FOO=1; gh pr merge 12 --merge"):
            self.gh_pr("dev", "feature/feat-a", self.head(self.web))
            self.assertAllow(self.run_gate(cmd, self.web))

class GhMergeArgs(unittest.TestCase):
    """BUG-173 (QA5): ``gh pr merge`` arguments read as gh reads them, so the gate checks the PR gh merges."""

    def p(self, line):
        from karvey_lib import guards
        return guards.gh_merge_args(line.split())

    def test_a_subject_that_looks_like_a_repo_is_a_subject(self):
        r = self.p("feature/feat-a --merge -t -Rorg/app-web -R org/other")
        self.assertEqual((r["repo"], r["fail"]), ("org/other", None))

    def test_combined_short_flags_carry_the_repo(self):
        self.assertEqual(self.p("12 -dR org/other")["repo"], "org/other")
        self.assertEqual(self.p("12 -dRorg/other")["repo"], "org/other")
        self.assertEqual(self.p("12 -Rorg/other")["repo"], "org/other")
        self.assertEqual(self.p("12 --repo=org/other")["repo"], "org/other")

    def test_a_repeated_repo_or_binding_fails_closed(self):
        self.assertIsNotNone(self.p("12 -R a/b -R c/d")["fail"])
        self.assertIsNotNone(self.p("12 --match-head-commit a --match-head-commit b")["fail"])

    def test_unknown_options_and_missing_values_fail_closed(self):
        self.assertIsNotNone(self.p("12 --merge --frobnicate")["fail"])
        self.assertIsNotNone(self.p("12 -R")["fail"])
        self.assertIsNotNone(self.p("12 -x")["fail"])

    def test_booleans_and_binding(self):
        r = self.p("12 --merge --admin=true --auto --match-head-commit abc")
        self.assertEqual((r["admin"], r["auto"], r["bound"], r["pos"]), (True, True, "abc", ["12"]))
        self.assertFalse(self.p("12 --admin=false")["admin"])
        r = self.p("12 -d=false --merge")
        self.assertEqual((r["fail"], r["pos"]), (None, ["12"]))

    def test_the_gate_blocks_what_it_cannot_read(self):
        from karvey_lib import guards
        self.assertIsNotNone(guards.gh_merge_args(["12", "-R", "a/b", "--repo", "c/d"])["fail"])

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
