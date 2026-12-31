"""Stage and check the guide's inline illustrations outside the repository."""

import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image


SOURCE = "https://trails-game.com/walkthrough/zero-kai-walkthrough/"
MAX_FILES = 96
MAX_FILE = 4 << 20
MAX_TOTAL = 48 << 20
MAX_PIXELS = 16 << 20
PREFIX = "assets/guide/pictures/"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def validate_url(url):
    if not isinstance(url, str) or len(url) > 1024:
        raise ValueError("Expected a short guide image URL")
    parsed = urlsplit(url)
    path = unquote(parsed.path, errors="strict")
    if (parsed.netloc not in {"cdn.trails-game.com", "trails-game.com"}
            or url != "https://" + parsed.netloc + quote(path, safe="/")
            or not re.fullmatch(r"/wp-content/uploads/20[0-9]{2}/(?:0[1-9]|1[012])/"
                                r"[^/\\%?#\x00-\x1f]{1,180}\.(?:jpe?g|png|webp)", path, re.I)):
        raise ValueError("Expected a direct, same-site guide image")
    return url


def inspect(data):
    if not 0 < len(data) <= MAX_FILE:
        raise ValueError("Image byte limit")
    with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
        width, height = image.size
        if (min(width, height) < 32 or max(width, height) > 8192
                or width * height > MAX_PIXELS or getattr(image, "is_animated", False)):
            raise ValueError("Unsupported image dimensions or animation")
        image.verify()
    with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
        image.load()
        return dict(sha256=sha256(data).hexdigest(), bytes=len(data), width=width, height=height,
                    format=image.format)


def references(book):
    if book["source"] != SOURCE or book["schema"] != 1:
        raise ValueError("Expected a prepared guide")
    urls = []
    for row in book["rows"]:
        if isinstance(row, dict):
            if row.keys() != {"kind", "url", "text"} or row["kind"] != "image":
                raise ValueError("Invalid picture reference")
            urls.append(validate_url(row["url"]))
            if len(urls) > MAX_FILES:
                raise ValueError("Too many pictures")
    return list(dict.fromkeys(urls))


def download(book, output):
    urls = references(book)
    output.mkdir(mode=0o700)
    opener = build_opener(NoRedirect())
    total = 0
    results = {}
    for number, url in enumerate(urls, 1):
        request = Request(url, headers={"Referer": SOURCE, "Accept": "image/png,image/jpeg,image/webp"})
        try:
            with opener.open(request, timeout=18) as response:
                if (response.status != 200 or response.geturl() != url
                        or response.headers.get_content_type() not in {"image/png", "image/jpeg", "image/webp"}):
                    raise ValueError("Unexpected response")
                data = response.read(MAX_FILE + 1)
            record = inspect(data)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            print(number, "unavailable:", type(error).__name__, flush=True)
            results[url] = None
            continue
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError("Guide image budget exceeded")
        destination = output / record["sha256"]
        if not destination.exists():
            with destination.open("xb") as stream:
                stream.write(data)
        results[url] = record
        print(number, record["format"], record["width"], record["height"], len(data), flush=True)
    with (output / "index.json").open("x", encoding="utf-8") as stream:
        json.dump(results, stream, indent=2)
    print("Available:", sum(bool(row) for row in results.values()), "/", len(urls), "Bytes:", total)


def read_assets(book, folder):
    urls = references(book)
    if not urls and folder is None:
        return {}, {}
    if folder is None:
        raise ValueError("This guide needs a local --pictures directory")
    index = folder / "index.json"
    if folder.is_symlink() or index.is_symlink() or not index.is_file() or index.stat().st_size > 256 << 10:
        raise ValueError("Missing or invalid picture index")
    records = json.loads(index.read_text(encoding="utf-8"))
    if not isinstance(records, dict) or set(records) != set(urls):
        raise ValueError("Pictures and article disagree")
    assets = {}
    total = 0
    for url in urls:
        record = records[url]
        if record is None:
            continue
        if not isinstance(record, dict) or not re.fullmatch("[0-9a-f]{64}", str(record.get("sha256"))):
            raise ValueError("Invalid guide image id")
        source = folder / record["sha256"]
        if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_FILE:
            raise ValueError("Missing or invalid guide image")
        data = source.read_bytes()
        total += len(data)
        if total > MAX_TOTAL or record != inspect(data):
            raise ValueError("Guide image mismatch or size limit")
        assets[PREFIX + record["sha256"]] = data
    return records, assets


def caption(row, number, heading):
    label = " ".join(row["text"].split())
    if label in {"", "配图"}:
        stem = Path(unquote(urlsplit(row["url"]).path)).stem
        label = re.sub(r"^zero_m\d+_?", "", stem).replace("_", " · ")
        if not label or re.fullmatch(r"[\d-]+", label):
            label = heading or "攻略配图"
    return f"图 {number} · {label[:64]}"


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--book", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true", required=True,
                        help="explicitly download only the prepared page's linked images")
    args = parser.parse_args()
    if args.book.stat().st_size > 4 << 20:
        parser.error("Guide too large")
    download(json.loads(args.book.read_text(encoding="utf-8")), args.output)
