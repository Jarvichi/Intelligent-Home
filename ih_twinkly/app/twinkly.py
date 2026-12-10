"""Twinkly tree client (local xled API, stdlib only). Never touches the tree's own timer."""
import base64, hashlib, json, os, time, urllib.error, urllib.request

KEY = b"evenmoresecret!!"   # the published, device-wide key of the Twinkly login handshake (not a secret)


def rc4(key, data):
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) % 256
        s[i], s[j] = s[j], s[i]
    i = j = 0
    out = bytearray()
    for b in data:
        i = (i + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        out.append(b ^ s[(s[i] + s[j]) % 256])
    return bytes(out)


def response_for(challenge_bytes):
    """sha1(rc4(challenge, key)) as hex: what the device expects back."""
    return hashlib.sha1(rc4(KEY, challenge_bytes)).hexdigest()


class TwinklyError(Exception):
    pass


class Tree:
    """One tree. A session token is kept and renewed on 401 or when it is older than 14 minutes."""

    def __init__(self, host, timeout=8, opener=None):
        self.host = host
        self.timeout = timeout
        self.token = None
        self.token_time = 0
        self._open = opener or urllib.request.urlopen

    def _call(self, method, path, body=None, raw=None, auth=True, token=None):
        url = "http://%s/xled/v1/%s" % (self.host, path)
        headers = {}
        data = None
        if raw is not None:
            data, headers["Content-Type"] = raw, "application/octet-stream"
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        if auth and (token or self.token):
            headers["X-Auth-Token"] = token or self.token
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with self._open(req, timeout=self.timeout) as r:
                txt = r.read()
        except urllib.error.HTTPError as e:
            raise TwinklyError("http %s on %s" % (e.code, path)) from None
        except (urllib.error.URLError, OSError) as e:
            raise TwinklyError("tree not reachable") from None
        try:
            return json.loads(txt or b"{}")
        except ValueError:
            raise TwinklyError("bad reply on " + path) from None

    def login(self):
        challenge = os.urandom(32)
        r = self._call("POST", "login", {"challenge": base64.b64encode(challenge).decode()}, auth=False)
        token = r.get("authentication_token")
        if not token:
            raise TwinklyError("login refused")
        # The device proves it knows the key; we answer with sha1(rc4(its challenge-response)).
        dev = r.get("challenge-response", "")
        try:
            ours = response_for(bytes.fromhex(dev))
        except ValueError:
            raise TwinklyError("bad challenge-response") from None
        v = self._call("POST", "verify", {"challenge-response": ours}, auth=True, token=token)
        if v.get("code") != 1000:
            raise TwinklyError("verify failed")
        self.token, self.token_time = token, time.time()

    def _ensure(self):
        if not self.token or time.time() - self.token_time > 840:
            self.login()

    def req(self, method, path, body=None, raw=None):
        self._ensure()
        try:
            r = self._call(method, path, body, raw)
        except TwinklyError as e:
            if "http 401" not in str(e):
                raise
            self.login()
            r = self._call(method, path, body, raw)
        return r

    # --- reads (no change to the lights) ---
    def gestalt(self):
        return self._call("GET", "gestalt", auth=False)

    def mode(self):
        return self.req("GET", "led/mode").get("mode", "")

    # --- writes ---
    def set_mode(self, mode):
        self._check(self.req("POST", "led/mode", {"mode": mode}), "set mode")

    def upload_movie(self, frames, leds, delay_ms):
        """frames = list of bytes, each leds*3 long (R,G,B per LED). Replaces the movie on the tree."""
        blob = b"".join(frames)
        if len(blob) != len(frames) * leds * 3:
            raise TwinklyError("frame size does not match the LED count")
        # Newer firmware (checked on the TWS250STV, family F): led/movie/full + led/movie/config.
        # Older firmware answers 404 there and uses led/movies/new + led/movies/full.
        try:
            self._check(self.req("POST", "led/movie/full", raw=blob), "upload")
        except TwinklyError as e:
            if "http 404" not in str(e):
                raise
            self.req("DELETE", "led/movies")
            self._check(self.req("POST", "led/movies/new", {
                "name": "ih_twinkly", "unique_id": "ih-twinkly-1", "descriptor_type": "rgb_raw",
                "leds_per_frame": leds, "frames_number": len(frames), "fps": round(1000.0 / delay_ms, 2)}), "new movie")
            self._check(self.req("POST", "led/movies/full", raw=blob), "upload")
        self._check(self.req("POST", "led/movie/config", {
            "frame_delay": int(delay_ms), "leds_number": leds, "frames_number": len(frames)}), "movie config")

    @staticmethod
    def _check(r, what):
        if r.get("code") != 1000:
            raise TwinklyError(what + " refused (code %s)" % r.get("code"))
