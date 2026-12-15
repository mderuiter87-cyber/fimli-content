#!/usr/bin/env python3
"""Bouwt feed.json voor Fimli (bouwplan 7.4 en 12.3).

Leest de witte lijst met kanalen (channels.json), haalt per kanaal de nieuwste
uploads op met de YouTube Data API v3 en schrijft één statisch bestand
feed.json met alleen gecontroleerde filmpjes.

Gebruikt: channels.list (contentDetails), playlistItems.list en videos.list
(snippet,status,contentDetails). search.list wordt niet gebruikt.

Quota per run (elke aanroep kost 1 eenheid):
  channels.list       1 per 50 kanalen
  playlistItems.list  1 per kanaal
  videos.list         1 per 50 filmpjes
Met 35 kanalen en 15 filmpjes per kanaal is dat ongeveer 1 + 35 + 11 = 47
eenheden per dag, ruim onder de grens van 200 uit het bouwplan.

De API-sleutel komt uit de omgevingsvariabele YOUTUBE_API_KEY (een GitHub
Action secret). De sleutel staat nooit in de app en nooit in dit bestand.

Gebruik:
  YOUTUBE_API_KEY=... python3 build_feed.py --channels channels.json --out feed.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.googleapis.com/youtube/v3"
MAX_DURATION_SECONDS = 40 * 60  # langste filmpje in de feed; de app speelt het in stukjes
MIN_DURATION_SECONDS = 60  # geen Shorts
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


class Quota:
    """Telt de gebruikte quota-eenheden."""

    def __init__(self) -> None:
        self.units = 0


def http_get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=20) as response:  # noqa: S310 (vast https-adres)
        return json.loads(response.read().decode("utf-8"))


def api_get(path: str, params: dict, key: str, quota: Quota, fetch=http_get_json) -> dict:
    query = urllib.parse.urlencode({**params, "key": key})
    quota.units += 1
    return fetch(f"{API}/{path}?{query}")


def parse_duration(iso: str) -> int:
    """ISO 8601-duur (PT4M13S) naar seconden; 0 als het niet te lezen is."""
    match = DURATION.match(iso or "")
    if not match:
        return 0
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def load_channels(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    channels = [c for c in data.get("channels", []) if c.get("enabled", True)]
    for channel in channels:
        if not CHANNEL_ID.match(channel.get("channelId", "")):
            raise ValueError(f"Ongeldig kanaal-ID: {channel.get('channelId')!r}")
    return channels


def upload_playlists(channels: list[dict], key: str, quota: Quota, fetch=http_get_json) -> dict[str, str]:
    """Kanaal-ID -> ID van de uploads-afspeellijst."""
    result: dict[str, str] = {}
    for group in chunks([c["channelId"] for c in channels], 50):
        data = api_get(
            "channels", {"part": "contentDetails", "id": ",".join(group), "maxResults": 50}, key, quota, fetch
        )
        for item in data.get("items", []):
            uploads = item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            if uploads:
                result[item["id"]] = uploads
    return result


def latest_video_ids(playlist_id: str, count: int, key: str, quota: Quota, fetch=http_get_json) -> list[str]:
    data = api_get(
        "playlistItems",
        {"part": "contentDetails", "playlistId": playlist_id, "maxResults": min(count, 50)},
        key,
        quota,
        fetch,
    )
    ids = [item.get("contentDetails", {}).get("videoId", "") for item in data.get("items", [])]
    return [i for i in ids if VIDEO_ID.match(i)]


def check_video(item: dict, channel: dict) -> dict | None:
    """Geeft de feed-regel voor een filmpje, of None als het afvalt.

    Eisen: van het kanaal uit de witte lijst, Made for Kids, insluitbaar,
    openbaar, geen live-uitzending en 1 tot 40 minuten lang. Een kanaal kan
    met minVideoSeconds een eigen ondergrens hebben (korte filmpjes zijn daar reclame).
    """
    status = item.get("status", {})
    snippet = item.get("snippet", {})
    details = item.get("contentDetails", {})
    if snippet.get("channelId") != channel["channelId"]:
        return None
    if status.get("madeForKids") is not True:
        return None
    if status.get("embeddable") is not True:
        return None
    if status.get("privacyStatus") != "public":
        return None
    if snippet.get("liveBroadcastContent", "none") != "none":
        return None
    duration = parse_duration(details.get("duration", ""))
    shortest = max(MIN_DURATION_SECONDS, int(channel.get("minVideoSeconds", 0) or 0))
    if duration < shortest or duration > MAX_DURATION_SECONDS:
        return None
    if not VIDEO_ID.match(item.get("id", "")):
        return None
    restriction = details.get("regionRestriction", {})
    return {
        "youtubeId": item["id"],
        "channelId": channel["channelId"],
        "publishedAt": snippet.get("publishedAt", ""),
        "durationSeconds": duration,
        "madeForKids": True,
        "embeddable": True,
        "regionsAllow": sorted(restriction.get("allowed", [])),
        "regionsBlock": sorted(restriction.get("blocked", [])),
        "languages": channel.get("languages", []),
        "levels": channel.get("levels", []),
        "topicTags": channel.get("topicTags", []),
    }


def build_feed(channels: list[dict], key: str, per_channel: int, fetch=http_get_json, now: float | None = None):
    quota = Quota()
    playlists = upload_playlists(channels, key, quota, fetch)
    by_channel = {c["channelId"]: c for c in channels}
    wanted: list[tuple[str, str]] = []  # (video-ID, kanaal-ID)
    for channel_id, playlist_id in playlists.items():
        try:
            for video_id in latest_video_ids(playlist_id, per_channel, key, quota, fetch):
                wanted.append((video_id, channel_id))
        except (urllib.error.URLError, KeyError, ValueError) as error:
            print(f"Kanaal {channel_id} overgeslagen: {error}", file=sys.stderr)

    owner = dict(wanted)
    videos: list[dict] = []
    for group in chunks(list(owner), 50):
        data = api_get(
            "videos", {"part": "snippet,status,contentDetails", "id": ",".join(group), "maxResults": 50}, key, quota, fetch
        )
        for item in data.get("items", []):
            channel = by_channel.get(owner.get(item.get("id", ""), ""))
            entry = check_video(item, channel) if channel else None
            if entry:
                videos.append(entry)

    videos.sort(key=lambda v: v["publishedAt"], reverse=True)
    stamp = time.time() if now is None else now
    feed = {
        # Loopt altijd op, zodat de app een nieuwere feed herkent.
        "version": int(stamp // 60),
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp)),
        "videos": videos,
    }
    return feed, quota.units


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--channels", default="channels.json")
    parser.add_argument("--out", default="feed.json")
    parser.add_argument("--per-channel", type=int, default=50, help="nieuwste uploads per kanaal (max 50)")
    parser.add_argument("--min-videos", type=int, default=10, help="bij minder filmpjes blijft de oude feed staan")
    args = parser.parse_args(argv)

    key = os.environ.get("YOUTUBE_API_KEY", "")
    if not key:
        print("YOUTUBE_API_KEY ontbreekt (zet hem als GitHub Action secret).", file=sys.stderr)
        return 2

    channels = load_channels(args.channels)
    feed, units = build_feed(channels, key, args.per_channel)
    print(f"{len(feed['videos'])} filmpjes van {len(channels)} kanalen, {units} quota-eenheden gebruikt.")
    if len(feed["videos"]) < args.min_videos:
        print("Te weinig filmpjes: de bestaande feed.json blijft staan.", file=sys.stderr)
        return 1
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(feed, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
