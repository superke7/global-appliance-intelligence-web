"""Compare the deployed daily page and feed to this checkout once."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
import json
import sys
import os
import re
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from publishing.validate_public_batch import publication_view

BASE = "https://superke7.github.io/global-appliance-intelligence-web/"
BJT = timezone(timedelta(hours=8))


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "a" and "item-title" in fields.get("class", "").split():
            match = re.search(r"/?articles/(gai-\d{8}-\d{3,})/(?:index\.html)?$", fields.get("href", ""))
            if match:
                self.ids.append(match[1])


def fetch(path):
    url = BASE + path + "?v=" + os.getenv("GITHUB_SHA", "manual")
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read()


def verify(day, batch, daily, rss):
    key = day.strftime("%Y%m%d")
    expected = {item["public_id"]: item["title"] for item in batch["items"]}
    if batch["batch_id"] != key + "-0715" or len(expected) != len(batch["items"]):
        raise ValueError("Invalid daily batch or repeated IDs")
    links = Links()
    links.feed(daily.decode("utf-8"))
    if (day.isoformat() + " 早报").encode() not in daily or sorted(links.ids) != sorted(expected):
        raise ValueError("Daily page date or article IDs differ")
    channel = ET.fromstring(rss).find("channel")
    if channel is None or parsedate_to_datetime(channel.findtext("lastBuildDate")).astimezone(BJT).date() != day:
        raise ValueError("RSS date differs")
    entries = channel.findall("item")
    if sorted(e.findtext("guid", "") for e in entries) != sorted(expected):
        raise ValueError("RSS article IDs differ")
    for e in entries:
        if e.findtext("title") != expected[e.findtext("guid")] or not e.findtext("{http://purl.org/rss/1.0/modules/content/}encoded"):
            raise ValueError("RSS title or article body differs")
    print(f"Verified {key}: {len(expected)} articles on Pages and RSS")


if __name__ == "__main__":
    day = datetime.now(BJT).date()
    key = day.strftime("%Y%m%d")
    path = Path("public-batches") / key / "public-batch.json"
    if path.exists():
        batch = publication_view(json.loads(path.read_text(encoding="utf-8")), key)
        verify(day, batch, fetch(f"daily/{key}/"), fetch("rss.xml"))
    elif os.getenv("REQUIRE_TODAY") == "1":
        raise SystemExit("Today's batch is missing")
    else:
        print("Code deployment with no batch for today")
