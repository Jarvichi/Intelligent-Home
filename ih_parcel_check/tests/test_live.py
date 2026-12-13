import os, sys, unittest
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
