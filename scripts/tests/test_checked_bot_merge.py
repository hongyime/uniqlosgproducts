"""Decision-matrix tests for .github/scripts/checked-bot-merge.py.

Adapted from hongyime/smucourses test_checked_bot_merge.py, plus this repo's
minimum-catalogue-size guard. Pure-function tests: no network, no gh calls.
Run: python -m unittest discover -s scripts/tests
"""
import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "checked-bot-merge.py"
spec = importlib.util.spec_from_file_location("checked_bot_merge", SCRIPT)
cbm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cbm)

HEAD = "abc123"


def make_pr(**overrides):
    pr = {
        "state": "open",
        "draft": False,
        "user": {"login": "github-actions[bot]"},
        "head": {"sha": HEAD, "ref": "data-sync/2026-12-13",
                 "repo": {"full_name": "hongyime/uniqlosgproducts"}},
        "base": {"ref": "main",
                 "repo": {"full_name": "hongyime/uniqlosgproducts", "default_branch": "main"}},
        "mergeable": True,
        "mergeable_state": "clean",
    }
    for key, value in overrides.items():
        pr[key] = value
    return pr


def passing_checks():
    return [
        {"name": "Build", "bucket": "pass", "state": "SUCCESS"},
        {"name": "Vercel", "bucket": "pass", "state": "SUCCESS"},
        {"name": "CI", "bucket": "pass", "state": "SUCCESS"},
    ]


def passing_required():
    return [{"name": "Build", "bucket": "pass"}, {"name": "Vercel", "bucket": "pass"}]


class DataSyncDecisionTests(unittest.TestCase):
    def decide(self, pr=None, required=None, checks=None, files=None, latest_products=2009):
        return cbm.decision(
            pr or make_pr(), required if required is not None else passing_required(),
            checks if checks is not None else passing_checks(), HEAD, set(),
            group="data-sync",
            files=files if files is not None else ["data/latest.json", "data/stores.json", "data/store-stock.json"],
            latest_products=latest_products,
        )

    def test_eligible(self):
        self.assertIsNone(self.decide())

    def test_checkpoint_file_allowed(self):
        self.assertIsNone(self.decide(files=["data/checkpoint-2026-12-13.jsonl"]))

    def test_non_data_path_refused(self):
        self.assertIn("non-data", self.decide(files=["scripts/scrape_uniqlo.py"]))

    def test_wrong_branch_refused(self):
        pr = make_pr()
        pr["head"]["ref"] = "feature/x"
        self.assertIn("not a data-sync branch", self.decide(pr=pr))

    def test_below_minimum_products_refused(self):
        self.assertIn("below minimum", self.decide(latest_products=20))

    def test_missing_vercel_required_refused(self):
        required = [{"name": "Build", "bucket": "pass"}]
        self.assertIn("required", self.decide(required=required))

    def test_required_pending_refused(self):
        required = [{"name": "Build", "bucket": "pass"}, {"name": "Vercel", "bucket": "pending"}]
        self.assertIn("not all passed", self.decide(required=required))

    def test_other_check_failing_refused(self):
        checks = passing_checks() + [{"name": "Bandit", "bucket": "fail", "state": "FAILURE"}]
        self.assertIn("unfinished or unsuccessful", self.decide(checks=checks))

    def test_draft_refused(self):
        self.assertIn("not an eligible", self.decide(pr=make_pr(draft=True)))

    def test_fork_refused(self):
        pr = make_pr()
        pr["head"]["repo"]["full_name"] = "someone/uniqlosgproducts"
        self.assertIn("fork", self.decide(pr=pr))

    def test_head_changed_refused(self):
        pr = make_pr()
        pr["head"]["sha"] = "different"
        self.assertIn("head changed", self.decide(pr=pr))

    def test_dirty_merge_state_refused(self):
        pr = make_pr(mergeable_state="dirty")
        self.assertIn("mergeability", self.decide(pr=pr))


class RequiredContextsTests(unittest.TestCase):
    def test_fallback_when_no_protection(self):
        self.assertEqual(cbm.required_contexts([], "data-sync"), ["Build", "Vercel"])
        self.assertEqual(cbm.required_contexts(None, "other"), ["Build"])
        self.assertEqual(cbm.required_contexts([], "dependabot"), ["Build"])

    def test_protection_contexts_preserved(self):
        self.assertEqual(cbm.required_contexts(["Build"], "data-sync"), ["Build"])


class OtherGroupRegressionTests(unittest.TestCase):
    def test_dependabot_eligible_with_build_only(self):
        pr = make_pr()
        pr["user"] = {"login": "dependabot[bot]"}
        pr["head"]["ref"] = "dependabot/pip/curl-cffi-1"
        checks = [{"name": "Build", "bucket": "pass", "state": "SUCCESS"}]
        required = [{"name": "Build", "bucket": "pass"}]
        self.assertIsNone(cbm.decision(pr, required, checks, HEAD, {"dependabot[bot]"}, group="dependabot"))

    def test_unlisted_author_refused(self):
        pr = make_pr()
        pr["user"] = {"login": "random-user"}
        checks = [{"name": "Build", "bucket": "pass", "state": "SUCCESS"}]
        required = [{"name": "Build", "bucket": "pass"}]
        self.assertIn("not an eligible", cbm.decision(pr, required, checks, HEAD, {"dependabot[bot]"}, group="dependabot"))


if __name__ == "__main__":
    unittest.main()
