import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_env   # first: isolates the tests
import unittest, model_tag as M
q = lambda *a, **k: None
def mk(desc="", hist=()): return {"id": 1, "description": desc, "history": [{"actor": a, "text": t} for a, t in hist]}
class TestModel(unittest.TestCase):
    def test_none(self): self.assertEqual(M.pick_model(mk("x"), q), "sonnet")
    def test_haiku(self): self.assertEqual(M.pick_model(mk("do [model haiku]"), q), "haiku")
    def test_owner_opus(self): self.assertEqual(M.pick_model(mk("x", [("owner", "[MODEL Opus]")]), q), "opus")
    def test_owner_fable(self): self.assertEqual(M.pick_model(mk("x", [("owner", "[model fable]")]), q), "fable")
    def test_worker_opus(self): self.assertEqual(M.pick_model(mk("[model opus]", [("worker", "[model fable]")]), q), "sonnet")
    def test_garbage(self): self.assertEqual(M.pick_model(mk("[model gpt9] [model ]"), q), "sonnet")
    def test_legacy(self): self.assertEqual(M.pick_legacy({"description": "[model opus]"}, q), "sonnet")
    def test_empty(self): self.assertEqual(M.pick_model(None, q), "sonnet")
if __name__ == "__main__": unittest.main()
