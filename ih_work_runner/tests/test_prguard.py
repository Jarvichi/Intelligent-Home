"""PR guard tests: a local bare 'origin', a clone and a fake gh (no network, no token)."""
import os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import prguard as P


def sh(cwd, *a): subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True)


class Guard(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.bare = os.path.join(self.root, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.bare], check=True)
        self.clone = os.path.join(self.root, "ih"); subprocess.run(["git", "clone", "-q", self.bare, self.clone], check=True, capture_output=True)
        os.makedirs(os.path.join(self.clone, "ih_x")); open(os.path.join(self.clone, "ih_x", "a.txt"), "w").write("a\n")
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "base"); sh(self.clone, "push", "-q", "origin", "HEAD:main")
        sh(self.clone, "fetch", "-q", "origin")
        P.REPO = "o/r"; self.calls = []

    def branch(self, name, text="b\n"):
        sh(self.clone, "checkout", "-q", "-b", name, "origin/main"); open(os.path.join(self.clone, "ih_x", "b.txt"), "w").write(text)
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "feature " + name); sh(self.clone, "checkout", "-q", "--detach", "origin/main")

    def gh(self, prs):
        return lambda cwd, args, token: prs

    def test_off_does_nothing(self):
        self.branch("f1"); r = P.scan("off", "", self.root, self.gh([]))
        self.assertEqual((r["checked"], r["actions"], r["attention"]), (0, [], []))

    def test_dry_reports_branch_without_pr_and_pushes_nothing(self):
        self.branch("f1"); r = P.scan("dry", "", self.root, self.gh([]))
        self.assertEqual(r["checked"], 1); self.assertTrue(any("f1" in a and "no PR" in a for a in r["attention"]))
        self.assertNotEqual(subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/f1"], cwd=self.bare).returncode, 0)

    def test_live_without_token_acts_as_dry(self):
        self.branch("f1"); r = P.scan("live", "", self.root, self.gh([]))
        self.assertIn("github_token is empty: running as dry", r["attention"]); self.assertEqual(r["actions"], [])

    def test_branch_with_open_pr_or_merged_same_tip_is_quiet(self):
        self.branch("f1"); self.branch("f2")
        tip2 = P.tip(self.clone, "f2")
        prs = [{"number": 1, "state": "OPEN", "headRefName": "f1", "headRefOid": "x", "mergeable": "MERGEABLE"},
               {"number": 2, "state": "MERGED", "headRefName": "f2", "headRefOid": tip2, "mergeable": "UNKNOWN"}]
        sh(self.clone, "push", "-q", "origin", "f1:f1")
        r = P.scan("dry", "", self.root, self.gh(prs)); self.assertEqual(r["attention"], [])

    def test_tip_merged_under_another_branch_name_is_quiet(self):
        self.branch("f1"); tip1 = P.tip(self.clone, "f1")
        prs = [{"number": 9, "state": "MERGED", "headRefName": "other-name", "headRefOid": tip1, "mergeable": "UNKNOWN"}]
        r = P.scan("dry", "", self.root, self.gh(prs)); self.assertEqual(r["attention"], [])

    def _land_on_main(self, name, squash_text="b\n"):
        """Put the same change on main through a different commit (new hash), as a merged PR would."""
        sh(self.clone, "checkout", "-q", "-B", "tmp", "origin/main"); open(os.path.join(self.clone, "ih_x", "b.txt"), "w").write(squash_text)
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "other " + name); sh(self.clone, "push", "-q", "origin", "tmp:main")
        sh(self.clone, "checkout", "-q", "--detach", "origin/main"); sh(self.clone, "fetch", "-q", "origin")

    def test_branch_already_in_main_different_hash_is_not_reopened(self):
        self.branch("stale"); self._land_on_main("stale")
        r = P.scan("live", "tok", self.root, self.gh([])); self.assertEqual(r["actions"], [])
        self.assertTrue(any("stale" in a and "already merged: delete branch" in a for a in r["attention"]))
        self.assertNotEqual(subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/stale"], cwd=self.bare).returncode, 0)

    def test_cherry_all_applied_detected(self):
        self.branch("c1"); sh(self.clone, "checkout", "-q", "-B", "tmp", "origin/main"); sh(self.clone, "cherry-pick", "-n", "c1"); sh(self.clone, "commit", "-qm", "picked c1")
        sh(self.clone, "push", "-q", "origin", "tmp:main"); sh(self.clone, "checkout", "-q", "--detach", "origin/main"); sh(self.clone, "fetch", "-q", "origin")
        self.assertIn("every commit", P.already_merged(self.clone, "c1", []))

    def test_mixed_branch_counts_only_new_commits(self):
        self.branch("mx"); sh(self.clone, "checkout", "-q", "mx")
        open(os.path.join(self.clone, "ih_x", "c.txt"), "w").write("c\n"); sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "second")
        sh(self.clone, "checkout", "-q", "-B", "tmp", "origin/main"); sh(self.clone, "cherry-pick", "mx~1")
        sh(self.clone, "push", "-q", "origin", "tmp:main"); sh(self.clone, "checkout", "-q", "--detach", "origin/main"); sh(self.clone, "fetch", "-q", "origin")
        self.assertEqual(P.new_commits(self.clone, "mx", 99), 1)
        r = P.scan("dry", "", self.root, self.gh([]))
        self.assertTrue(any("mx: 1 new commit(s), no PR" in x and "Next:" in x for x in r["attention"]))

    def test_already_merged_message_has_next_step(self):
        self.branch("stale"); self._land_on_main("stale")
        r = P.scan("dry", "", self.root, self.gh([]))
        self.assertTrue(any("Next: git branch -D stale" in x for x in r["attention"]))

    def test_same_title_merged_pr_detected(self):
        self.branch("t1"); self._land_on_main("t1", "changed later\n")
        self.assertEqual(P.already_merged(self.clone, "t1", []), "")
        self.assertIn("same title", P.already_merged(self.clone, "t1", [{"state": "MERGED", "title": "feature t1"}]))

    def test_closed_pr_same_tip_not_reopened(self):
        self.branch("cl1"); t = P.tip(self.clone, "cl1")
        prs = [{"number": 9, "state": "CLOSED", "title": "x", "headRefName": "cl1", "headRefOid": t, "mergeable": "UNKNOWN"}]
        r = P.scan("live", "tok", self.root, self.gh(prs)); self.assertEqual(r["actions"], [])
        self.assertTrue(any("cl1" in a and "closed by a person" in a for a in r["attention"]))

    def test_only_changelog_differs_is_already_merged(self):
        w = lambda n, t: open(os.path.join(self.clone, "ih_x", n), "w").write(t)
        sh(self.clone, "checkout", "-q", "-b", "chg", "origin/main"); w("b.txt", "same\n"); w("CHANGELOG.md", "0.8.4 mine\n")
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "chg feature"); sh(self.clone, "checkout", "-q", "--detach", "origin/main")
        sh(self.clone, "checkout", "-q", "-B", "tmp", "origin/main"); w("b.txt", "same\n"); w("CHANGELOG.md", "0.8.6 theirs\n")
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "main version"); sh(self.clone, "push", "-q", "origin", "tmp:main")
        sh(self.clone, "checkout", "-q", "--detach", "origin/main"); sh(self.clone, "fetch", "-q", "origin")
        self.assertIn("changelog/version text aside", P.already_merged(self.clone, "chg", []))

    def test_unmerged_branch_not_flagged(self):
        self.branch("new1"); self.assertEqual(P.already_merged(self.clone, "new1", []), "")

    def test_unpushed_commits_on_open_pr_reported(self):
        self.branch("f1"); prs = [{"number": 1, "state": "OPEN", "headRefName": "f1", "headRefOid": "x", "mergeable": "MERGEABLE"}]
        r = P.scan("dry", "", self.root, self.gh(prs)); self.assertTrue(any("unpushed" in a for a in r["attention"]))

    def test_conflict_clean_merge_is_tested_in_dry_and_nothing_pushed(self):
        self.branch("f1"); sh(self.clone, "push", "-q", "origin", "f1:f1")
        sh(self.clone, "checkout", "-q", "-B", "tmp", "origin/main"); open(os.path.join(self.clone, "m.txt"), "w").write("m\n")
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "main moves"); sh(self.clone, "push", "-q", "origin", "tmp:main"); sh(self.clone, "checkout", "-q", "--detach", "origin/main")
        prs = [{"number": 1, "state": "OPEN", "headRefName": "f1", "headRefOid": "x", "mergeable": "CONFLICTING"}]
        before = subprocess.run(["git", "rev-parse", "f1"], cwd=self.bare, capture_output=True, text=True).stdout
        r = P.scan("dry", "", self.root, self.gh(prs)); self.assertEqual(r["actions"], [])
        self.assertEqual(before, subprocess.run(["git", "rev-parse", "f1"], cwd=self.bare, capture_output=True, text=True).stdout)

    def test_real_conflict_needs_a_person(self):
        self.branch("f1", "branch\n"); sh(self.clone, "push", "-q", "origin", "f1:f1")
        sh(self.clone, "checkout", "-q", "-B", "tmp", "origin/main"); open(os.path.join(self.clone, "ih_x", "b.txt"), "w").write("main\n")
        sh(self.clone, "add", "-A"); sh(self.clone, "commit", "-qm", "main edits b"); sh(self.clone, "push", "-q", "origin", "tmp:main"); sh(self.clone, "checkout", "-q", "--detach", "origin/main")
        prs = [{"number": 1, "state": "OPEN", "headRefName": "f1", "headRefOid": "x", "mergeable": "CONFLICTING"}]
        r = P.scan("dry", "", self.root, self.gh(prs)); self.assertTrue(any("needs a person" in a for a in r["attention"]))

    def test_uncommitted_addon_edit_reported(self):
        open(os.path.join(self.clone, "ih_x", "a.txt"), "w").write("changed\n"); open(os.path.join(self.clone, "notes.txt"), "w").write("x")
        r = P.scan("dry", "", self.root, self.gh([])); self.assertTrue(any("uncommitted add-on edits" in a for a in r["attention"]))
        self.assertEqual(len([a for a in r["attention"] if "uncommitted" in a]), 1)

    def test_scrub_hides_tokens(self):
        self.assertNotIn("ghp_abc123", P.scrub("fatal ghp_abc123 x")); self.assertNotIn("SECRET", P.scrub("a SECRET b", "SECRET"))

    def test_gh_failure_is_reported_not_raised(self):
        def boom(*a): raise RuntimeError("gh failed: no")
        r = P.scan("dry", "", self.root, boom); self.assertIn("gh failed", r["error"])


if __name__ == "__main__":
    unittest.main()
