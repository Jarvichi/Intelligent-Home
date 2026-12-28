"""Broker lookup tests: a fake broker client, made-up values, no network."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import brokerlookup  # noqa: E402
import cooking_client  # noqa: E402
import profile_client  # noqa: E402

PORTS = {"ih_cooking": 8809, "ih_displays": 8805}
NAMES = [p[1] for p in brokerlookup.PAIRS]


class Fake:
    def __init__(self, secrets=None, error=None, port=None):
        self.secrets, self.last_error, self.port, self.asked = secrets or {}, error, port, []

    def get_secret(self, name):
        self.asked.append(name)
        return self.secrets.get(name)

    def find_addon(self, name):
        return {"url": "http://peer-%s:%d" % (name, self.port or PORTS[name])}


def options(**more):
    base = {"broker_url": "http://broker.invalid:8790", "broker_key": "module-key-x"}
    for key, _, _, url_key, _, _ in brokerlookup.PAIRS:
        base[key] = ""
        base[url_key] = ""
    base.update(more)
    return base


def secrets():
    return {n: "value-" + n for n in NAMES}


class LookupTest(unittest.TestCase):
    def run_lookup(self, opts, client):
        self.lines = []
        link = brokerlookup.Lookup(opts, self.lines.append, client)
        return link, link.refresh()

    def test_match_uses_broker_and_keeps_filled_address(self):
        opts = options(cooking_token="value-ih_cooking_token", cooking_url="http://mine:1")
        _, source = self.run_lookup(opts, Fake(secrets()))
        self.assertEqual((source["cooking_token"], source["cooking_url"], opts["cooking_url"]), ("broker", "option", "http://mine:1"))

    def test_differs_keeps_option_and_takes_no_address(self):
        opts = options(displays_token="typed-secret")
        _, source = self.run_lookup(opts, Fake(secrets()))
        self.assertEqual((source["displays_token"], opts["displays_token"], opts["displays_url"]), ("differs", "typed-secret", ""))

    def test_empty_takes_token_and_address(self):
        opts = options()
        self.run_lookup(opts, Fake(secrets()))
        for key, secret, _, url_key, addon, port in brokerlookup.PAIRS:
            self.assertEqual(opts[key], "value-" + secret)
            self.assertEqual(opts[url_key], "http://peer-%s:%d" % (addon, port))

    def test_wrong_port_is_not_used(self):
        opts = options()
        self.run_lookup(opts, Fake(secrets(), port=9999))
        self.assertEqual((opts["cooking_url"], opts["displays_url"]), ("", ""))

    def test_broker_off_keeps_options_and_asks_once(self):
        opts = options(displays_token="typed-secret")
        client = Fake(error="URLError")
        before = dict(opts)
        self.run_lookup(opts, client)
        self.assertEqual(opts, before)
        self.assertEqual(len(client.asked), 1)

    def test_not_set_up_touches_nothing(self):
        opts = options(broker_url="", broker_key="")
        before = dict(opts)
        client = Fake(secrets())
        _, source = self.run_lookup(opts, client)
        self.assertEqual((source, opts, client.asked, self.lines), ({}, before, [], []))

    def test_later_loss_restores_the_options(self):
        opts = options()
        client = Fake(secrets())
        link, _ = self.run_lookup(opts, client)
        client.secrets = {}
        link.refresh()
        self.assertEqual((opts["cooking_token"], opts["cooking_url"]), ("", ""))

    def test_no_values_in_logs(self):
        opts = options(displays_token="typed-secret", cooking_url="http://mine:1")
        self.run_lookup(opts, Fake(secrets()))
        text = "\n".join(self.lines)
        for value in list(secrets().values()) + ["typed-secret", "module-key-x", "http"]:
            self.assertNotIn(value, text)
        self.assertEqual({line.split(": ")[1] for line in self.lines}, {"broker", "option", "differs"})

    def test_set_up_builds_the_shipped_client(self):
        before = set(sys.modules)
        try:
            link = brokerlookup.Lookup(options(), lambda text: None)
            self.assertEqual((link.client.module, type(link.client).__name__), ("ih_display_wall", "Broker"))
        finally:   # other tests load another add-on's ihlib in this process
            for name in set(sys.modules) - before:
                if name.split(".")[0] == "ihlib":
                    del sys.modules[name]

    def test_apply_updates_the_running_clients(self):
        clients = dict(cooking=cooking_client.CookingClient("", ""), displays=profile_client.ProfileClient("", "", ""))
        opts = options()
        self.run_lookup(opts, Fake(secrets()))
        brokerlookup.apply(opts, **clients)
        for name, client in clients.items():
            self.assertEqual((client.url, client.token), (opts[name + "_url"], opts[name + "_token"]))


if __name__ == "__main__":
    unittest.main()
