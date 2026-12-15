"""Tests voor build_feed.py met een nagebootste YouTube Data API.

Draaien: python3 -m unittest tools/test_build_feed.py
"""
import json
import os
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(__file__))
import build_feed  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# In de app-repository staat de lijst in assets/content, in fimli-content
# naast het script.
_LOCAL = os.path.join(HERE, "channels.json")
CHANNELS = build_feed.load_channels(
    _LOCAL if os.path.exists(_LOCAL) else os.path.join(os.path.dirname(HERE), "assets", "content", "channels.json")
)


def video(video_id, channel_id, **overrides):
    item = {
        "id": video_id,
        "snippet": {"channelId": channel_id, "publishedAt": "2026-12-10T10:00:00Z", "liveBroadcastContent": "none"},
        "status": {"madeForKids": True, "embeddable": True, "privacyStatus": "public"},
        "contentDetails": {"duration": "PT4M13S"},
    }
    for path, value in overrides.items():
        section, field = path.split("__")
        item[section][field] = value
    return item


class FakeApi:
    """Antwoordt als de Data API en onthoudt alle aanroepen."""

    def __init__(self, videos_per_channel=3, broken=None):
        self.calls = []
        self.videos_per_channel = videos_per_channel
        self.broken = broken or {}

    def __call__(self, url):
        parsed = urllib.parse.urlparse(url)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        endpoint = parsed.path.rsplit("/", 1)[-1]
        self.calls.append((endpoint, params))
        if endpoint == "channels":
            return {
                "items": [
                    {"id": c, "contentDetails": {"relatedPlaylists": {"uploads": "UU" + c[2:]}}}
                    for c in params["id"].split(",")
                ]
            }
        if endpoint == "playlistItems":
            channel = "UC" + params["playlistId"][2:]
            index = [c["channelId"] for c in CHANNELS].index(channel)
            return {
                "items": [
                    {"contentDetails": {"videoId": f"v{index:03d}_{n:06d}"}} for n in range(self.videos_per_channel)
                ]
            }
        if endpoint == "videos":
            items = []
            for video_id in params["id"].split(","):
                channel = CHANNELS[int(video_id[1:4])]["channelId"]
                items.append(video(video_id, channel, **self.broken.get(video_id, {})))
            return {"items": items}
        raise AssertionError(f"onverwachte aanroep: {endpoint}")


class BuildFeedTest(unittest.TestCase):
    def test_duur(self):
        self.assertEqual(build_feed.parse_duration("PT4M13S"), 253)
        self.assertEqual(build_feed.parse_duration("PT1H2M3S"), 3723)
        self.assertEqual(build_feed.parse_duration("PT45S"), 45)
        self.assertEqual(build_feed.parse_duration("P0D"), 0)
        self.assertEqual(build_feed.parse_duration("onzin"), 0)

    def test_alleen_gecontroleerde_filmpjes(self):
        channel = CHANNELS[0]
        cid = channel["channelId"]
        ok = build_feed.check_video(video("abcdefghijk", cid), channel)
        self.assertEqual(ok["durationSeconds"], 253)
        self.assertEqual(ok["languages"], channel["languages"])
        for overrides in (
            {"status__madeForKids": False},
            {"status__embeddable": False},
            {"status__privacyStatus": "unlisted"},
            {"contentDetails__duration": "PT41M"},
            {"contentDetails__duration": "PT30S"},
            {"snippet__liveBroadcastContent": "live"},
            {"snippet__channelId": "UCxxxxxxxxxxxxxxxxxxxxxx"},
        ):
            self.assertIsNone(build_feed.check_video(video("abcdefghijk", cid, **overrides), channel), overrides)

    def test_ondergrens_per_kanaal(self):
        channel = {**CHANNELS[0], "minVideoSeconds": 420}
        cid = channel["channelId"]
        self.assertIsNone(build_feed.check_video(video("abcdefghijk", cid), channel))
        long = build_feed.check_video(video("abcdefghijk", cid, contentDetails__duration="PT16M"), channel)
        self.assertEqual(long["durationSeconds"], 960)

    def test_regio(self):
        channel = CHANNELS[0]
        entry = build_feed.check_video(
            video("abcdefghijk", channel["channelId"], contentDetails__regionRestriction={"blocked": ["NL", "BE"]}),
            channel,
        )
        self.assertEqual(entry["regionsBlock"], ["BE", "NL"])
        self.assertEqual(entry["regionsAllow"], [])

    def test_hele_run_blijft_onder_het_quotum_en_gebruikt_geen_search(self):
        api = FakeApi(videos_per_channel=15)
        feed, units = build_feed.build_feed(CHANNELS, "sleutel", 15, fetch=api, now=1_800_000_000)
        self.assertLess(units, 200)
        self.assertEqual(units, len(api.calls))
        self.assertNotIn("search", {endpoint for endpoint, _ in api.calls})
        # Kanalen met een ondergrens laten de korte testfilmpjes vallen.
        zonder_ondergrens = [c for c in CHANNELS if not c.get("minVideoSeconds")]
        self.assertEqual(len(feed["videos"]), 15 * len(zonder_ondergrens))
        self.assertEqual(feed["version"], 30_000_000)
        allowed = {c["channelId"] for c in CHANNELS}
        for entry in feed["videos"]:
            self.assertIn(entry["channelId"], allowed)
            self.assertTrue(entry["madeForKids"] and entry["embeddable"])
            self.assertRegex(entry["youtubeId"], build_feed.VIDEO_ID)
        json.dumps(feed)

    def test_afgekeurde_filmpjes_vallen_af(self):
        api = FakeApi(videos_per_channel=2, broken={"v000_000000": {"status__madeForKids": False}})
        feed, _ = build_feed.build_feed(CHANNELS, "sleutel", 2, fetch=api)
        ids = {v["youtubeId"] for v in feed["videos"]}
        self.assertNotIn("v000_000000", ids)
        self.assertIn("v000_000001", ids)

    def test_sleutel_ontbreekt(self):
        old = os.environ.pop("YOUTUBE_API_KEY", None)
        try:
            self.assertEqual(build_feed.main(["--channels", "x.json"]), 2)
        finally:
            if old is not None:
                os.environ["YOUTUBE_API_KEY"] = old


if __name__ == "__main__":
    unittest.main()
