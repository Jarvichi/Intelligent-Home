"""The trace store keeps spans in memory and writes the file in batches (task 744: one fsync of the whole file per trace wore the NVMe)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import trace_store

NOW = 1_800_000_000.0


def payload(trace="a" * 32, span="b" * 16):
    return {"trace_id": trace, "spans": [{"span_id": span, "parent_span_id": None, "component": "persona", "operation": "reply",
                                          "status": "ok", "reason": "", "started_at": NOW - 5, "duration_ms": 1200}]}


class BatchedWrites(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "traces.json")
        with mock.patch("threading.Thread"):   # no background loops in tests
            self.store = trace_store.TraceStore(self.path, clock=lambda: NOW)

    def tearDown(self):
        self.dir.cleanup()

    def stored(self):
        return self.store.table.load()

    def test_record_does_not_write_the_database(self):
        code, body = self.store.record(payload())
        self.assertEqual((code, body["accepted"]), (200, 1))
        self.assertEqual(self.stored(), {})
        self.assertTrue(self.store.dirty)

    def test_flush_writes_once_and_survives_a_reload(self):
        self.store.record(payload())
        self.store.record(payload(span="c" * 16))
        self.assertTrue(self.store.flush())
        self.assertFalse(self.store.dirty)
        with mock.patch("threading.Thread"):
            again = trace_store.TraceStore(self.path, clock=lambda: NOW)
        self.assertEqual(len(again.spans), 2)

    def test_flush_with_nothing_new_does_not_write(self):
        self.store.record(payload())
        self.store.flush()
        with mock.patch.object(self.store, "_save") as save:
            self.assertTrue(self.store.flush())
            save.assert_not_called()

    def test_many_records_make_one_write(self):
        with mock.patch.object(self.store, "_save") as save:
            for i in range(20):
                self.store.record(payload(span=("%016x" % (i + 1))))
            self.store.flush()
            self.assertEqual(save.call_count, 1)

    def test_failed_write_keeps_the_batch_for_the_next_try(self):
        self.store.record(payload())
        with mock.patch.object(self.store, "_save", side_effect=OSError("disk")):
            self.assertFalse(self.store.flush())
        self.assertTrue(self.store.dirty)
        self.assertTrue(self.store.flush())
        self.assertEqual(len(self.stored()), 1)

    def test_reads_see_unwritten_spans(self):
        self.store.record(payload())
        self.assertEqual(self.store.list()["traces"][0]["trace_id"], "a" * 32)
        self.assertEqual(len(self.store.get("a" * 32)["spans"]), 1)


if __name__ == "__main__":
    unittest.main()
