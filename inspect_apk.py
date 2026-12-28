"""Inspect a KoTo Lite APK: launcher / shortcut / notification icons, OCR assets, native libs.

Writes icon-sheet.png next to the current directory and prints a markdown report.

Usage: python3 inspect_apk.py app.apk
"""

import io
import os
import re
import struct
import sys
import zipfile

from PIL import Image, ImageDraw, ImageFont

ANDROID_NS = 'http://schemas.android.com/apk/res/android'

ICON_NAMES = re.compile(
    r'^(ic_launcher|ic_launcher_round|ic_launcher_monochrome|ic_launcher_foreground|'
    r'ic_launcher_background|ic_shortcut_default|koto_ic_stat|koto_ic_mono|'
    r'ic_stat|ic_shortcut|ic_launcher_shortcut|bear.*|totoro.*)$',
    re.I,
)
OCR_ASSET = re.compile(r'(mlkit|ocr|tesseract|\.tflite$|\.binarypb$|\.bincfg$|conv_model|lstm_model|LabelMap)', re.I)
VIDEO_LIB = re.compile(r'(avcodec|avformat|avutil|swscale|swresample|media3ext|vlc|ffmpeg|mpv|ijk|ffprobe)', re.I)


# ---------------------------------------------------------------- string pools

def _uleb(buf, off):
    result = 0
    shift = 0
    while True:
        byte = buf[off]
        off += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, off
        shift += 7


def string_pool(buf, off):
    count, _styles, flags, strings_start, _styles_start = struct.unpack_from('<IIIII', buf, off + 8)
    utf8 = bool(flags & 0x100)
    offsets = [struct.unpack_from('<I', buf, off + 28 + 4 * i)[0] for i in range(count)]
    base = off + strings_start
    out = []
    for rel in offsets:
        pos = base + rel
        if utf8:
            def length(q):
                n = buf[q]
                if n & 0x80:
                    return ((n & 0x7F) << 8) | buf[q + 1], q + 2
                return n, q + 1
            _chars, pos = length(pos)
            n, pos = length(pos)
            out.append(buf[pos:pos + n].decode('utf-8', 'replace'))
        else:
            n = struct.unpack_from('<H', buf, pos)[0]
            pos += 2
            if n & 0x8000:
                n2 = struct.unpack_from('<H', buf, pos)[0]
                pos += 2
                n = ((n & 0x7FFF) << 16) | n2
            out.append(buf[pos:pos + n * 2].decode('utf-16-le', 'replace'))
    size = struct.unpack_from('<I', buf, off + 4)[0]
    return out, size


# ---------------------------------------------------------------- binary xml

def parse_axml(buf):
    strings, _ = string_pool(buf, 8)
    elements = []
    off = 8
    while off + 8 <= len(buf):
        chunk_type, _header_size, size = struct.unpack_from('<HHI', buf, off)
        if size == 0:
            break
        if chunk_type == 0x0102:
            _ns, name, attr_start, attr_size, attr_count = struct.unpack_from('<IIHHH', buf, off + 16)
            attrs = {}
            for i in range(attr_count):
                base = off + 16 + attr_start + i * attr_size
                _ans, aname, _araw, _vsize, _res0, atype, adata = struct.unpack_from('<IIIHBBI', buf, base)
                key = strings[aname] if aname < len(strings) else str(aname)
                if atype == 0x03:
                    value = strings[adata] if adata < len(strings) else ''
                elif atype == 0x01:
                    value = ('@0x%08x' % adata)
                else:
                    value = adata
                attrs[key] = value
            elements.append((strings[name] if name < len(strings) else str(name), attrs))
        off += size
    return elements


# ---------------------------------------------------------------- resources table

def parse_arsc(buf):
    """Return (global strings, [(type, name, data_type, data)])."""
    header_size = struct.unpack_from('<H', buf, 2)[0]
    total = struct.unpack_from('<I', buf, 4)[0]
    off = header_size
    global_strings, gsize = string_pool(buf, off)
    off += gsize
    entries = []
    while off + 8 <= total:
        ctype, _chs, csize = struct.unpack_from('<HHI', buf, off)
        if csize == 0:
            break
        if ctype == 0x0200:
            entries.extend(_parse_package(buf, off))
        off += csize
    return global_strings, entries


def _parse_package(buf, pkg_off):
    header_size = struct.unpack_from('<H', buf, pkg_off + 2)[0]
    size = struct.unpack_from('<I', buf, pkg_off + 4)[0]
    type_strings_off = struct.unpack_from('<I', buf, pkg_off + 268)[0]
    key_strings_off = struct.unpack_from('<I', buf, pkg_off + 276)[0]
    type_strings, _ = string_pool(buf, pkg_off + type_strings_off)
    key_strings, _ = string_pool(buf, pkg_off + key_strings_off)
    out = []
    off = pkg_off + header_size
    end = pkg_off + size
    while off + 8 <= end:
        ctype, chs, csize = struct.unpack_from('<HHI', buf, off)
        if csize == 0:
            break
        if ctype == 0x0201:
            out.extend(_parse_type(buf, off, chs, type_strings, key_strings))
        off += csize
    return out


def _parse_type(buf, off, chs, type_strings, key_strings):
    type_id = buf[off + 8]
    entry_count = struct.unpack_from('<I', buf, off + 12)[0]
    entries_start = struct.unpack_from('<I', buf, off + 16)[0]
    type_name = type_strings[type_id - 1] if 0 < type_id <= len(type_strings) else str(type_id)
    out = []
    idx_off = off + chs
    for i in range(entry_count):
        try:
            eo = struct.unpack_from('<I', buf, idx_off + 4 * i)[0]
        except struct.error:
            break
        if eo == 0xFFFFFFFF:
            continue
        e = off + entries_start + eo
        try:
            esize, eflags = struct.unpack_from('<HH', buf, e)
        except struct.error:
            continue
        if eflags & 0x0008:  # compact entry: key index then value inline
            key_idx = struct.unpack_from('<I', buf, e + 4)[0]
            data = struct.unpack_from('<I', buf, e + 8)[0]
            dtype = (esize >> 8) & 0xFF
        else:
            key_idx = struct.unpack_from('<I', buf, e + 4)[0]
            if eflags & 0x0001:
                continue
            v = e + esize
            _vsize, _res0, dtype = struct.unpack_from('<HBB', buf, v)
            data = struct.unpack_from('<I', buf, v + 4)[0]
        name = key_strings[key_idx] if key_idx < len(key_strings) else str(key_idx)
        out.append((type_name, name, dtype, data))
    return out


def resource_files(arsc_buf):
    """{resource name: [zip paths]} for mipmap and drawable entries pointing at files."""
    strings, entries = parse_arsc(arsc_buf)
    found = {}
    for type_name, name, dtype, data in entries:
        if not type_name.startswith(('mipmap', 'drawable')):
            continue
        if dtype == 0x03 and data < len(strings):
            path = strings[data]
            if path.startswith('res/'):
                found.setdefault(name, []).append(path)
    return found


# ---------------------------------------------------------------- vector drawables

TOKEN = re.compile(r'([MmLlHhVvCcSsQqTtAaZz])|(-?\d*\.?\d+(?:e-?\d+)?)')


def flatten_path(path_data, steps=12):
    """Very small SVG path flattener: enough for Android vector drawables."""
    tokens = [(m.group(1), m.group(2)) for m in TOKEN.finditer(path_data)]
    polys = []
    cur = []
    x = y = 0.0
    start = (0.0, 0.0)
    cmd = None
    args = []
    i = 0

    def flush():
        nonlocal cur
        if len(cur) > 2:
            polys.append(list(cur))
        cur = []

    def cubic(p0, p1, p2, p3):
        for s in range(1, steps + 1):
            t = s / steps
            mt = 1 - t
            cur.append((
                mt ** 3 * p0[0] + 3 * mt ** 2 * t * p1[0] + 3 * mt * t ** 2 * p2[0] + t ** 3 * p3[0],
                mt ** 3 * p0[1] + 3 * mt ** 2 * t * p1[1] + 3 * mt * t ** 2 * p2[1] + t ** 3 * p3[1],
            ))

    def quad(p0, p1, p2):
        for s in range(1, steps + 1):
            t = s / steps
            mt = 1 - t
            cur.append((
                mt ** 2 * p0[0] + 2 * mt * t * p1[0] + t ** 2 * p2[0],
                mt ** 2 * p0[1] + 2 * mt * t * p1[1] + t ** 2 * p2[1],
            ))

    while i < len(tokens):
        letter, number = tokens[i]
        if letter:
            cmd = letter
            i += 1
            if cmd in 'Zz':
                flush()
                x, y = start
            continue
        args.append(float(number))
        i += 1
        rel = cmd.islower()
        c = cmd.upper()
        need = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7}.get(c, 0)
        if need == 0 or len(args) < need:
            continue
        a, args = args[:need], args[need:]
        if c == 'M':
            nx, ny = a
            if rel:
                nx, ny = x + nx, y + ny
            flush()
            cur = [(nx, ny)]
            x, y = nx, ny
            start = (nx, ny)
            cmd = 'l' if rel else 'L'
        elif c == 'L':
            nx, ny = a
            if rel:
                nx, ny = x + nx, y + ny
            cur.append((nx, ny))
            x, y = nx, ny
        elif c == 'H':
            nx = x + a[0] if rel else a[0]
            cur.append((nx, y))
            x = nx
        elif c == 'V':
            ny = y + a[0] if rel else a[0]
            cur.append((x, ny))
            y = ny
        elif c == 'C':
            p1 = (x + a[0], y + a[1]) if rel else (a[0], a[1])
            p2 = (x + a[2], y + a[3]) if rel else (a[2], a[3])
            p3 = (x + a[4], y + a[5]) if rel else (a[4], a[5])
            cubic((x, y), p1, p2, p3)
            x, y = p3
        elif c == 'S':
            p2 = (x + a[0], y + a[1]) if rel else (a[0], a[1])
            p3 = (x + a[2], y + a[3]) if rel else (a[2], a[3])
            cubic((x, y), (x, y), p2, p3)
            x, y = p3
        elif c == 'Q':
            p1 = (x + a[0], y + a[1]) if rel else (a[0], a[1])
            p2 = (x + a[2], y + a[3]) if rel else (a[2], a[3])
            quad((x, y), p1, p2)
            x, y = p2
        elif c == 'T':
            p2 = (x + a[0], y + a[1]) if rel else (a[0], a[1])
            quad((x, y), (x, y), p2)
            x, y = p2
        elif c == 'A':
            p2 = (x + a[5], y + a[6]) if rel else (a[5], a[6])
            cur.append(p2)
            x, y = p2
    flush()
    return polys


def render_vector(buf, size=256, color=(0, 0, 0)):
    """Render an Android vector drawable (binary XML) to an RGBA image."""
    try:
        elements = parse_axml(buf)
    except Exception:
        return None, 'unparseable'
    polys = []
    for name, attrs in elements:
        if name != 'path':
            continue
        data = attrs.get('pathData')
        if not isinstance(data, str) or not data:
            continue
        polys.extend(flatten_path(data))
    if not polys:
        return None, 'no paths'
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    width = max(maxx - minx, 1e-6)
    height = max(maxy - miny, 1e-6)
    scale = (size * 0.86) / max(width, height)
    image = Image.new('RGBA', (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    for poly in polys:
        pts = [((px - minx) * scale + size * 0.07, (py - miny) * scale + size * 0.07) for px, py in poly]
        if len(pts) > 2:
            draw.polygon(pts, fill=color + (255,))
    return image, 'ok'


# ---------------------------------------------------------------- sheet

def label_font(size):
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def build_sheet(tiles):
    """tiles: [(title, Image)] -> contact sheet image."""
    cols = 3
    cell_w, cell_h = 300, 330
    rows = max(1, (len(tiles) + cols - 1) // cols)
    sheet = Image.new('RGB', (cols * cell_w, rows * cell_h), (246, 247, 249))
    draw = ImageDraw.Draw(sheet)
    font = label_font(15)
    for index, (title, image) in enumerate(tiles):
        cx = (index % cols) * cell_w
        cy = (index // cols) * cell_h
        draw.rectangle([cx + 8, cy + 8, cx + cell_w - 8, cy + cell_h - 8], fill=(255, 255, 255), outline=(206, 210, 216))
        thumb = image.copy()
        thumb.thumbnail((240, 240))
        if thumb.mode == 'RGBA':
            sheet.paste(thumb, (cx + (cell_w - thumb.width) // 2, cy + 20 + (240 - thumb.height) // 2), thumb)
        else:
            sheet.paste(thumb, (cx + (cell_w - thumb.width) // 2, cy + 20 + (240 - thumb.height) // 2))
        line = title
        draw.text((cx + 16, cy + 272), line[:40], fill=(31, 35, 40), font=font)
    return sheet


# ---------------------------------------------------------------- main

def main(path):
    apk = zipfile.ZipFile(path)
    names = apk.namelist()
    arsc = apk.read('resources.arsc')
    mapping = resource_files(arsc)

    print('### icon resources in the APK')
    print()
    print('| resource | file in apk | bytes | rendered |')
    print('| --- | --- | --- | --- |')

    tiles = []
    seen_paths = set()
    for name in sorted(mapping):
        if not ICON_NAMES.match(name):
            continue
        best = None
        configs = 0
        for res_path in sorted(set(mapping[name])):
            if res_path in seen_paths:
                continue
            try:
                raw = apk.read(res_path)
            except KeyError:
                continue
            configs += 1
            image = None
            note = '-'
            if res_path.endswith(('.png', '.webp')):
                try:
                    image = Image.open(io.BytesIO(raw)).convert('RGBA')
                    note = '%dx%d raster' % image.size
                except Exception as error:
                    note = 'unreadable: %s' % error
            else:
                image, status = render_vector(raw, 256)
                note = 'vector %s' % status
            rank = (image.size[0] * image.size[1]) if image is not None else -1
            if best is None or rank > best[0]:
                best = (rank, res_path, len(raw), note, image)
        if best is None:
            print('| %s | (no readable config) | - | - |' % name)
            continue
        _rank, res_path, size_bytes, note, image = best
        seen_paths.add(res_path)
        print('| %s | %s | %d | %s, %d config(s) |' % (name, res_path, size_bytes, note, configs))
        if image is not None:
            tiles.append(('%s (%s)' % (name, os.path.basename(res_path)), image))

    print()
    print('### adaptive icon and manifest icon reference')
    print()
    manifest = parse_axml(apk.read('AndroidManifest.xml'))
    for element, attrs in manifest:
        if element == 'application':
            for key in ('icon', 'roundIcon'):
                if key in attrs:
                    print('- application %s: %s' % (key, attrs[key]))
    for name in ('ic_launcher', 'ic_launcher_round', 'ic_launcher_monochrome'):
        for res_path in sorted(mapping.get(name, [])):
            if not res_path.endswith('.xml'):
                continue
            try:
                elements = parse_axml(apk.read(res_path))
            except Exception:
                continue
            refs = []
            for element, attrs in elements:
                if 'drawable' in attrs:
                    refs.append('%s -> %s' % (element, attrs['drawable']))
            if refs:
                print('- %s (%s): %s' % (name, res_path, '; '.join(refs)))

    print()
    print('### OCR / ML model assets')
    print()
    ocr = [n for n in names if n.startswith('assets/') and OCR_ASSET.search(n)]
    print('count: %d' % len(ocr))
    for entry in ocr[:20]:
        print('- %s (%d bytes)' % (entry, apk.getinfo(entry).file_size))
    if len(ocr) > 20:
        print('- ... and %d more' % (len(ocr) - 20))

    print()
    print('### native libraries')
    print()
    libs = [n for n in names if n.startswith('lib/') and n.endswith('.so')]
    print('| library | bytes |')
    print('| --- | --- |')
    for entry in sorted(libs):
        print('| %s | %d |' % (entry, apk.getinfo(entry).file_size))
    video = [n for n in libs if VIDEO_LIB.search(os.path.basename(n))]
    print()
    print('video/ffmpeg native libraries: %d %s' % (len(video), sorted(video) if video else ''))

    sheet = build_sheet(tiles)
    sheet.save('icon-sheet.png')
    print()
    print('icon sheet written: icon-sheet.png (%dx%d, %d tiles)' % (sheet.width, sheet.height, len(tiles)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
