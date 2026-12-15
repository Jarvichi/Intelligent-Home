import os, sys, time, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import main


class Live(unittest.TestCase):
    chk = {"name": "parcel", "cams": ["front_door"], "yes_means": "parcel on the doorstep"}

    def test_no_token_no_post(self):
        with mock.patch("urllib.request.urlopen") as u:
            self.assertFalse(main.post_alert({}, self.chk, "front_door_1.jpg"))
            u.assert_not_called()

    def test_posts_text(self):
        with mock.patch("urllib.request.urlopen") as u:
            self.assertTrue(main.post_alert({"discord_bot_token": "t", "discord_channel_id": "1"}, self.chk, "front_door_1.jpg"))
            body = u.call_args[0][0].data.decode()
            self.assertIn("front door", body)
            self.assertNotIn("front_door_1", body)

    def test_failure_is_swallowed(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError):
            self.assertFalse(main.post_alert({"discord_bot_token": "t", "discord_channel_id": "1"}, self.chk, "x_1.jpg"))


if __name__ == "__main__":
    unittest.main()


class Retry(unittest.TestCase):
    def setUp(self):
        main.STATE["dry"] = False

    def test_retries_then_succeeds(self):
        with mock.patch.object(main, "ask", side_effect=[RuntimeError("agents did not answer"), "No."]) as a, mock.patch.object(main, "note_call"):
            self.assertEqual(main.ask_retry({"max_age_seconds": 600}, b"x", "n", "q", time.time(), sleep=lambda s: None), "No.")
        self.assertEqual(a.call_count, 2)

    def test_gives_up_after_three(self):
        with mock.patch.object(main, "ask", side_effect=RuntimeError("agents did not answer")) as a, mock.patch.object(main, "note_call"):
            with self.assertRaises(RuntimeError):
                main.ask_retry({"max_age_seconds": 600}, b"x", "n", "q", time.time(), sleep=lambda s: None)
        self.assertEqual(a.call_count, 3)

    def test_timeout_and_cap_not_retried(self):
        for msg in ("timed out", "spend cap reached"):
            with mock.patch.object(main, "ask", side_effect=RuntimeError(msg)) as a, mock.patch.object(main, "is_cap_error", return_value="cap" in msg):
                with self.assertRaises(RuntimeError):
                    main.ask_retry({"max_age_seconds": 600}, b"x", "n", "q", time.time(), sleep=lambda s: None)
            self.assertEqual(a.call_count, 1)

    def test_stale_picture_not_retried(self):
        with mock.patch.object(main, "ask", side_effect=RuntimeError("x")) as a:
            with self.assertRaises(RuntimeError):
                main.ask_retry({"max_age_seconds": 10}, b"x", "n", "q", time.time() - 9, sleep=lambda s: None)
        self.assertEqual(a.call_count, 1)

    def test_failure_post_live_only(self):
        chk = {"name": "parcel", "cams": ["front_door"]}
        opts = {"discord_bot_token": "t", "discord_channel_id": "1"}
        with mock.patch("urllib.request.urlopen") as u:
            self.assertTrue(main.post_failure(opts, chk, "front_door_1.jpg"))
            self.assertIn(b"front door", u.call_args[0][0].data)
        main.STATE["dry"] = True
        with mock.patch("urllib.request.urlopen") as u:
            self.assertFalse(main.post_failure(opts, chk, "front_door_1.jpg"))
            u.assert_not_called()
