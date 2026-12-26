import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_env   # first: isolates the tests
import os, sys, unittest
import done_check as DC
import queue_worker as Q
class Resolve(unittest.TestCase):
    def test_full_done_closes_without_question(self):
        r = DC.resolve_already_done({"outcome": "already_done", "summary": "s", "note": "n", "evidence": "brain home/x.md; add-on ih_x", "question": "ok?"})
        self.assertEqual(r["outcome"], "done"); self.assertNotIn("question", r); self.assertIn("ih_x", r["note"])
    def test_no_evidence_not_trusted(self):
        r = DC.resolve_already_done({"outcome": "already_done", "summary": "s", "note": "n"}); self.assertEqual(r["outcome"], "progress")
    def test_partial_keeps_question_about_remaining(self):
        r = DC.resolve_already_done({"outcome": "already_done", "summary": "s", "note": "n", "evidence": "commit abc", "remaining": "dashboard card", "question": "Add card?"})
        self.assertEqual(r["outcome"], "needs_ok"); self.assertIn("Remaining: dashboard card", r["note"])
        self.assertEqual(DC.resolve_already_done({"outcome": "already_done", "summary": "s", "note": "n", "evidence": "e", "remaining": "x"})["outcome"], "progress")
    def test_other_outcomes_untouched(self):
        for x in ({"outcome": "done"}, {"outcome": "needs_ok", "question": "q"}, None): self.assertEqual(DC.resolve_already_done(x), x)
class Rules(unittest.TestCase):
    def test_linked_plan_rule(self):
        self.assertIn('AI job <id>', DC.DONE_CHECK_RULES); self.assertIn('good or wrong', DC.DONE_CHECK_RULES)
class Schema(unittest.TestCase):
    def test_schemas(self):
        for s in (Q.SCHEMA,):
            self.assertIn("already_done", s["properties"]["outcome"]["enum"]); self.assertIn("evidence", s["properties"]); self.assertIn("remaining", s["properties"]); self.assertIn("questions", s["properties"])
class Hints(unittest.TestCase):
    def test_comment_hint(self):
        d = "x\n(comment 12 Nov) this is already built, see the display\n(comment 12 Nov) please do blue\n[needs-ok #3] q"
        self.assertEqual(len(DC.comment_hints(d)), 1); self.assertIn("THE OWNER'S COMMENTS", DC.hint_block(d)); self.assertEqual(DC.hint_block("no comments"), "")
class Dups(unittest.TestCase):
    def test_similarity(self):
        self.assertGreater(DC.similar("Add battery audit to the display", "Handoff: add battery audit to display"), 0.72)
        self.assertLess(DC.similar("Buy paint", "Fix the garage door"), 0.3)
    def test_find(self):
        h = DC.find_duplicates("Build moving checklist", ["Build the moving checklist"], ["Fix lights"], [("Moving checklist", "lifestyle/moving-checklist.md")])
        self.assertEqual(h[0][0], "open"); self.assertEqual(DC.find_duplicates("Paint shed", ["Fix lights"], [], []), [])
RES = {"outcome": "needs_you", "summary": "Prepared the quote request.", "note": "draft in brain", "what": "Phone the plumber and book a visit", "question": "Which day suits?"}


class NeedsYou(unittest.TestCase):
    def test_rules_tell_worker_when_to_use_it(self):
        self.assertIn("needs_you", DC.DONE_CHECK_RULES); self.assertIn("ONLY for technical dead ends", DC.DONE_CHECK_RULES)
    def test_marker_new_number_and_text(self):
        d, n = DC.apply_needs_you("old", RES, "13 Nov", lambda: 9)
        self.assertEqual(n, 9); self.assertIn("[needs-you #9] Phone the plumber and book a visit Question: Which day suits?", d); self.assertTrue(d.startswith("old"))
    def test_marker_reask_keeps_number_and_replaces_line(self):
        d, n = DC.apply_needs_you("x\n[needs-you #4] old text\ny", RES, "13 Nov", lambda: 99)
        self.assertEqual(n, 4); self.assertEqual(d.count("[needs-you #4]"), 1); self.assertNotIn("old text", d)
    def test_open_needs_you(self):
        self.assertTrue(DC.open_needs_you("[needs-you #3] a")); self.assertFalse(DC.open_needs_you("[needs-you #3] a\n[done-you #3] 13 Nov")); self.assertFalse(DC.open_needs_you("[needs-ok #3] a"))
    def test_what_falls_back_to_summary(self):
        self.assertEqual(DC.needs_you_what({"summary": "S"}), "S")


if __name__ == "__main__": unittest.main()
