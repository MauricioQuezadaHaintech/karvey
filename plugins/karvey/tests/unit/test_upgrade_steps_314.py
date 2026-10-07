"""The 3.14.0 project-upgrade steps (wave2-structural architecture §7.4) on the anonymised legacy fixture."""
import json
import unittest

import _gitrepo as g
import _path  # noqa: F401  (puts scripts/ on sys.path)
from karvey_lib import upgrade
from test_upgrade_steps import PJ, SPEC60, SPEC61, FixtureCase


def home_digest(home):
    return {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}


def tree(root):
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}


class Since(FixtureCase):
    def test_every_new_step_is_since_3_14_0(self):
        by = {s["id"]: s for s in upgrade.load_catalogue()}
        for sid in ("lane-infer", "approvals-deploy-retire", "branch-flow-mode", "knowledge-sync-declare",
                    "judges-budget-ignored", "global-patch-lane", "evidence-into-changes", "checks-overrides-known"):
            self.assertEqual(by[sid]["since"], "3.14.0", sid)


class LaneInfer(FixtureCase):
    def test_a_change_without_lane_gets_the_inferred_lane(self):
        row, res = self.row("lane-infer")
        self.assertEqual(row["status"], "applies")
        self.assertEqual([e.path for e in res.edits], [SPEC60], "archived changes are history (D-14)")
        self.assertIn("fixture-60: standard", row["summary"])
        self.apply(["lane-infer"])
        data = json.loads(self.read(SPEC60))
        self.assertEqual(data["lane"], "standard")
        self.assertEqual(list(data).index("lane"), list(data).index("phase") + 1, "lane sits after phase")
        self.assertEqual(self.row("lane-infer")[0]["status"], "nothing")

    def test_type_gives_its_lane_and_a_set_lane_is_kept(self):
        self.write("docs/spec/changes/fixture-64/spec.json", {"change_id": "fixture-64", "phase": "impl",
                                                              "type": "hotfix", "approvals": {}})
        self.write("docs/spec/changes/fixture-65/spec.json", {"change_id": "fixture-65", "phase": "impl",
                                                              "lane": "patch", "approvals": {}})
        row, res = self.row("lane-infer")
        self.assertIn("fixture-64: hotfix", row["summary"])
        self.assertNotIn("fixture-65", row["summary"])

    def test_the_migrate_steps_leave_lane_to_this_step(self):
        p = self.plan()
        for sid in ("schema-migrate", "schema-migrate-proposed"):
            for e in p.results[sid].edits:
                if e.path == SPEC60:
                    self.assertNotIn('"lane"', e.text, sid)
        self.apply(["schema-migrate"])
        self.assertNotIn("lane", json.loads(self.read(SPEC60)))
        self.assertEqual(self.row("schema-migrate-proposed")[0]["status"], "nothing")


class ApprovalsDeployRetire(FixtureCase):
    def setUp(self):
        super().setUp()
        self.write("docs/spec/changes/fixture-66/spec.json", {
            "change_id": "fixture-66", "phase": "deployed", "lane": "standard",
            "approvals": {"qa": {"approved": True}, "deploy": {"approved": True, "date": "2026-01-02",
                                                               "env": "prod", "version": "1.2.0"}}})
        self.write("docs/spec/changes/fixture-67/spec.json", {
            "change_id": "fixture-67", "phase": "impl", "lane": "standard", "approvals": {"deploy": {}}})

    def test_a_deploy_with_data_moves_one_without_is_removed(self):
        row, res = self.row("approvals-deploy-retire")
        self.assertEqual(row["status"], "applies")
        self.assertIn("fixture-66: → deploys[]", row["summary"])
        self.assertIn("fixture-67: removed", row["summary"])
        self.apply(["approvals-deploy-retire"])
        d66 = json.loads(self.read("docs/spec/changes/fixture-66/spec.json"))
        self.assertNotIn("deploy", d66["approvals"])
        self.assertEqual(d66["approvals"]["qa"], {"approved": True})
        self.assertEqual(d66["deploys"][0]["env"], "prod")
        self.assertEqual(d66["deploys"][0]["version"], "1.2.0")
        self.assertTrue(d66["deploys"][0]["at"].startswith("2026-01-02"))
        d67 = json.loads(self.read("docs/spec/changes/fixture-67/spec.json"))
        self.assertEqual((d67["approvals"], "deploys" in d67), ({}, False))
        self.assertEqual(self.row("approvals-deploy-retire")[0]["status"], "nothing")

    def test_schema_migrate_leaves_approvals_deploy_to_this_step(self):
        p = self.plan()
        self.assertNotIn("docs/spec/changes/fixture-66/spec.json", [e.path for e in p.results["schema-migrate"].edits])
        self.apply(["schema-migrate"])
        self.assertIn("deploy", json.loads(self.read("docs/spec/changes/fixture-66/spec.json"))["approvals"])


class ProjectKeys(FixtureCase):
    def test_branch_flow_mode_declares_the_derived_mode(self):
        row, _ = self.row("branch-flow-mode")
        self.assertEqual(row["status"], "applies")
        self.assertIn("env-branches", row["summary"])  # the fixture: dev → main
        self.apply(["branch-flow-mode"])
        self.assertEqual(json.loads(self.read(PJ))["branch_flow"]["mode"], "env-branches")
        self.assertEqual(self.row("branch-flow-mode")[0]["status"], "nothing")

    def test_branch_flow_mode_trunk_when_integration_is_production(self):
        data = json.loads(self.read(PJ))
        data["branch_flow"]["integration"] = "main"
        self.write(PJ, data)
        self.assertIn("trunk", self.row("branch-flow-mode")[0]["summary"])

    def test_knowledge_sync_only_where_a_graph_exists(self):
        self.assertEqual(self.row("knowledge-sync-declare")[0]["status"], "nothing")
        self.write("graphify-out/graph.json", {"nodes": []})
        row, _ = self.row("knowledge-sync-declare")
        self.assertEqual(row["status"], "applies")
        self.apply(["knowledge-sync-declare"])
        self.assertEqual(json.loads(self.read(PJ))["knowledge_sync"], "graphify")
        self.assertEqual(self.row("knowledge-sync-declare")[0]["status"], "nothing")

    def test_knowledge_sync_pending_marker_counts_and_a_declared_value_wins(self):
        self.write("docs/spec/.graph-pending", "docs/spec/x.md\n")
        self.assertEqual(self.row("knowledge-sync-declare")[0]["status"], "applies")
        data = json.loads(self.read(PJ))
        data["knowledge_sync"] = "none"
        self.write(PJ, data)
        self.assertEqual(self.row("knowledge-sync-declare")[0]["status"], "nothing", "an explicit none is kept")

    def test_judges_budget_is_removed_and_the_rest_kept(self):
        self.assertEqual(self.row("judges-budget-ignored")[0]["status"], "nothing")
        data = json.loads(self.read(PJ))
        data["judges"] = {"enabled": True, "budget": 3}
        self.write(PJ, data)
        self.assertEqual(self.row("judges-budget-ignored")[0]["status"], "applies")
        self.apply(["judges-budget-ignored"])
        self.assertEqual(json.loads(self.read(PJ))["judges"], {"enabled": True})

    def test_unknown_checks_overrides_are_reported_never_changed(self):
        data = json.loads(self.read(PJ))
        data["checks"] = {"schema.strict": "warn", "bogus.check": "off"}
        self.write(PJ, data)
        row, res = self.row("checks-overrides-known")
        self.assertEqual((row["status"], row["report_only"]), ("report", True))
        self.assertIn("bogus.check", row["summary"])
        self.assertNotIn("schema.strict", row["summary"])
        before = tree(self.root)
        rep = self.apply(["checks-overrides-known"])
        self.assertEqual((rep.applied, rep.shown), ([], ["checks-overrides-known"]))
        self.assertEqual(tree(self.root), before)


class HumanSteps(FixtureCase):
    def test_evidence_split_is_a_diff_nothing_moves(self):
        self.assertEqual(self.row("evidence-into-changes")[0]["status"], "nothing")
        self.write("docs/test_evidence.md", "# Evidence\n\n## fixture-60\nrun 1 green\n\n## Other\nx\n")
        row, res = self.row("evidence-into-changes")
        self.assertEqual(row["status"], "human")
        self.assertIn("docs/spec/changes/fixture-60/test_evidence.md", res.diff)
        self.assertIn("+run 1 green", res.diff)
        self.assertNotIn("Other", res.diff)
        before = tree(self.root)
        rep = self.apply(["evidence-into-changes"])
        self.assertEqual((rep.applied, rep.shown), ([], ["evidence-into-changes"]))
        self.assertEqual(tree(self.root), before)

    def test_global_patch_lane_is_a_diff_and_the_home_is_never_written(self):
        self.assertEqual(self.row("global-patch-lane")[0]["status"], "nothing", "no CLAUDE.md")
        g.write(self.home, ".claude/CLAUDE.md", "- Bugs: record a BUG-NN and route with /karvey-iterate.\n")
        row, res = self.row("global-patch-lane")
        self.assertEqual(row["status"], "human")
        self.assertIn("`patch` lane", res.diff)
        before = home_digest(self.home)
        rep = self.apply(["global-patch-lane"])
        self.assertEqual(rep.shown, ["global-patch-lane"])
        self.assertEqual(home_digest(self.home), before)
        g.write(self.home, ".claude/CLAUDE.md", "- Bugs: BUG-NN; small ones take the `patch` lane.\n")
        self.assertEqual(self.row("global-patch-lane")[0]["status"], "nothing")


class Archive(FixtureCase):
    def test_no_3_14_step_touches_the_archive(self):
        before = self.read(SPEC61)
        p = self.plan()
        for sid, res in p.results.items():
            self.assertFalse(any("archive/" in e.path for e in res.edits), sid)
        self.apply(["lane-infer", "branch-flow-mode"])
        self.assertEqual(self.read(SPEC61), before)


if __name__ == "__main__":
    unittest.main()
