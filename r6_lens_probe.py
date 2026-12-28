#!/usr/bin/env python3
"""Step 0 probe: does the keyless Google Lens OCR endpoint still answer, and can we
build the protobuf request by hand (no kotlinx.serialization)?

Mirrors Kaisoku's LensProtocol.kt request shape and reads the text layout back.
"""
import io
import json
import random
import struct
import sys
import time
import urllib.error
import urllib.request

from PIL import Image, ImageDraw, ImageFont

ENDPOINT = "https://lensfrontend-pa.googleapis.com/v1/crupload"
API_KEY = "AIzaSyDr2UxVnv_U85Abh" + "hY8XSHSIavUW0DC-sY"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

PLATFORM_WEB = 3
SURFACE_CHROMIUM = 4
FILTER_AUTO = 7


# ---------- protobuf writer ----------
def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def tag(field: int, wire: int) -> bytes:
    return varint((field << 3) | wire)


def vi(field: int, value: int) -> bytes:
    return tag(field, 0) + varint(value)


def ld(field: int, payload: bytes) -> bytes:
    return tag(field, 2) + varint(len(payload)) + payload


def strf(field: int, value: str) -> bytes:
    return ld(field, value.encode("utf-8"))


def f32(field: int, value: float) -> bytes:
    return tag(field, 5) + struct.pack("<f", value)


# ---------- protobuf reader ----------
def read_varint(buf: bytes, i: int):
    shift = 0
    val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        if not b & 0x80:
            return val, i
        shift += 7


def parse_message(buf: bytes):
    """Return {field: [(wire, value), ...]} or None if it is not a clean message."""
    out = {}
    i = 0
    n = len(buf)
    try:
        while i < n:
            key, i = read_varint(buf, i)
            field, wire = key >> 3, key & 7
            if wire == 0:
                val, i = read_varint(buf, i)
            elif wire == 1:
                val = buf[i:i + 8]
                i += 8
            elif wire == 2:
                ln, i = read_varint(buf, i)
                val = buf[i:i + ln]
                i += ln
            elif wire == 5:
                val = buf[i:i + 4]
                i += 4
            else:
                return None
            out.setdefault(field, []).append((wire, val))
        if i != n:
            return None
        return out
    except (IndexError, ValueError):
        return None


def sub(msg, field):
    for wire, val in msg.get(field, []):
        if wire == 2:
            parsed = parse_message(val)
            if parsed is not None:
                return parsed
    return None


def subs(msg, field):
    res = []
    for wire, val in msg.get(field, []):
        if wire == 2:
            parsed = parse_message(val)
            if parsed is not None:
                res.append(parsed)
    return res


def text_of(msg, field):
    for wire, val in msg.get(field, []):
        if wire == 2:
            try:
                return val.decode("utf-8")
            except UnicodeDecodeError:
                return ""
    return ""


def floats(msg):
    return [struct.unpack("<f", val)[0] for wire, val in msg.get(1, []) if wire == 5]


# ---------- request ----------
def build_request(jpeg: bytes, width: int, height: int, language: str) -> bytes:
    uuid = int(time.time() * 1000) * 1_000_000 + random.randrange(1_000_000)
    request_id = vi(1, uuid) + vi(2, 1) + vi(3, 1)
    locale = strf(1, language) + strf(2, "US") + strf(3, "America/New_York")
    applied_filter = vi(1, FILTER_AUTO)
    filters = ld(1, applied_filter)
    client_context = vi(1, PLATFORM_WEB) + vi(2, SURFACE_CHROMIUM) + ld(4, locale) + ld(17, filters)
    request_context = ld(3, request_id) + ld(4, client_context)
    payload = ld(1, jpeg)
    metadata = vi(1, width) + vi(2, height)
    image_data = ld(1, payload) + ld(3, metadata)
    objects_request = ld(1, request_context) + ld(3, image_data)
    return ld(1, objects_request)


# ---------- test image ----------
def make_page(path: str):
    w, h = 900, 1400
    img = Image.new("RGB", (w, h), (245, 245, 245))
    d = ImageDraw.Draw(img)
    try:
        big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
    except OSError:
        big = small = ImageFont.load_default()
    # three speech bubbles with English dialogue
    bubbles = [
        ((60, 80, 520, 220), "I will never give up!"),
        ((330, 380, 840, 540), "Then show me what you are made of."),
        ((90, 720, 610, 880), "This is the last page of the chapter."),
    ]
    for (box, text) in bubbles:
        d.ellipse(box, fill=(255, 255, 255), outline=(20, 20, 20), width=4)
        tw = d.textlength(text, font=small)
        d.text(((box[0] + box[2] - tw) / 2, (box[1] + box[3]) / 2 - 16), text, font=small, fill=(10, 10, 10))
    d.text((60, 1100), "CHAPTER 42", font=big, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    img.save(path)
    return buf.getvalue(), w, h


def main():
    jpeg, w, h = make_page("/tmp/lens_probe_page.jpg")
    body = build_request(jpeg, w, h, "en")
    print(f"request bytes: {len(body)} for image {w}x{h}, jpeg {len(jpeg)}B")
    req = urllib.request.Request(
        ENDPOINT,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/x-protobuf",
            "X-Goog-Api-Key": API_KEY,
            "User-Agent": UA,
            "Accept-Language": "en,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            status = resp.status
            data = resp.read()
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.reason)
        print(e.read()[:800])
        return 1
    except Exception as e:  # noqa: BLE001
        print("network error:", e)
        return 1
    print("status", status, "response bytes", len(data))
    root = parse_message(data)
    if root is None:
        print("could not parse response as protobuf")
        print(data[:200])
        return 1
    objects = sub(root, 2)
    text = sub(objects, 3) if objects else None
    layout = sub(text, 1) if text else None
    if layout is None:
        print("no text layout in response; top-level fields:", sorted(root.keys()))
        if objects:
            print("objectsResponse fields:", sorted(objects.keys()))
        if text:
            print("text fields:", sorted(text.keys()))
        return 1
    lang = text_of(text, 2) if text else ""
    paragraphs = subs(layout, 1)
    print("content language:", lang or "(none)", "paragraphs:", len(paragraphs))
    found = 0
    for p in paragraphs:
        words = []
        for line in subs(p, 2):
            for word in subs(line, 1):
                words.append(text_of(word, 2))
        sentence = " ".join(w for w in words if w).strip()
        geo = sub(p, 3)
        box = sub(geo, 1) if geo else None
        if not sentence:
            continue
        found += 1
        if box:
            nums = [v for f in (1, 2, 3, 4) for v in [struct.unpack("<f", val)[0] for wire, val in box.get(f, []) if wire == 5]]
            ctype = [v for wire, v in box.get(6, []) if wire == 0]
            print(f"  [{found}] {sentence!r} box={[round(x, 3) for x in nums]} coord={ctype}")
        else:
            print(f"  [{found}] {sentence!r} (no box)")
    print("blocks found:", found)
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
