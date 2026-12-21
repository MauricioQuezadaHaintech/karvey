"""BUG-52: the PR lookup of `az repos pr update` must reach the organization the command names.

Fixed on main by BUG-141 (a9cd831); this pins the CLI path (the REST path is in test_prodgate_pipeline.py)."""
import unittest
from unittest import mock

import _path  # noqa: F401
from karvey_lib import guards as gd

ORG = "https://dev.azure.com/acme"


def _candidates(command):
    seg = mock.Mock(cwd=None, argv0="az", argv=command.split())
    ctx = mock.Mock()
    ctx.parsed.segments = [seg]
    with mock.patch.object(gd, "git_targets", return_value=[]), \
            mock.patch.object(gd, "_wrapped_command", return_value=None):
        return [c for c in gd.prod_candidates(ctx) if c.kind == "az"]


def _lookup_argv(command):
    seen = {}

    def fake(argv, cwd, budget):
        seen["argv"] = argv
        return {"targetRefName": "refs/heads/dev", "sourceRefName": "refs/heads/fix/x", "title": "t"}, None
    with mock.patch.object(gd, "_run_cli", fake):
        gd.pr_info(_candidates(command)[0], None, 5)
    return seen["argv"]


class AzPrLookupKeepsTheOrganization(unittest.TestCase):
    def test_prod_candidates_carries_the_org(self):
        self.assertEqual(_candidates("az repos pr update --id 9 --status completed --org " + ORG)[0].org, ORG)

    def test_org_is_forwarded(self):
        argv = _lookup_argv("az repos pr update --id 9 --status completed --org " + ORG)
        self.assertEqual(argv[:5], ["az", "repos", "pr", "show", "--id"])
        self.assertEqual(argv[argv.index("--org") + 1], ORG)

    def test_organization_long_form_is_forwarded(self):
        self.assertIn(ORG, _lookup_argv("az repos pr update --id 9 --status completed --organization=" + ORG))

    def test_without_org_nothing_is_added(self):
        self.assertEqual(_lookup_argv("az repos pr update --id 9 --status completed"),
                         ["az", "repos", "pr", "show", "--id", "9", "--output", "json"])


if __name__ == "__main__":
    unittest.main()
