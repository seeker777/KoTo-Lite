"""Inspect a KoTo Lite APK: identity, signature, size, leftover code and locales.

Usage: python3 verify_apk.py path/to/app.apk
Prints a markdown table for the workflow step summary.
"""

import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import zipfile

EXPECTED_PACKAGE = 'org.skepsun.kototoro.lite'
EXPECTED_VERSION_NAME = '2.6.4'
EXPECTED_VERSION_CODE = 1286
EXPECTED_CERT_SHA256 = (
    '4C:88:D5:E9:04:7F:BD:10:B8:40:5D:28:AB:46:E1:11:48:49:D5:B5:3C:56:88:4B:05:B4:A4:CA:4E:56:CE:39'
)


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
    _type, _header_size, size = struct.unpack_from('<HHI', buf, off)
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
    return out, size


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
                _ans, aname, _araw, _size, _res0, atype, adata = struct.unpack_from('<IIIHBBI', buf, base)
                key = strings[aname] if aname < len(strings) else str(aname)
                if atype == 0x03:
                    value = strings[adata] if adata < len(strings) else ''
                elif atype == 0x12:
                    value = bool(adata)
                else:
                    value = adata
                attrs[key] = value
            elements.append((strings[name] if name < len(strings) else str(name), attrs))
        off += size
    return elements


def signing_certs(path):
    data = open(path, 'rb').read()
    eocd = data.rfind(b'PK\x05\x06')
    if eocd < 0:
        return []
    cd_off = struct.unpack_from('<I', data, eocd + 16)[0]
    if data[cd_off - 16:cd_off] != b'APK Sig Block 42':
        return []
    footer = struct.unpack_from('<Q', data, cd_off - 24)[0]
    pos = cd_off - footer - 8 + 8
    end = cd_off - 24
    blocks = {}
    while pos < end:
        plen = struct.unpack_from('<Q', data, pos)[0]
        block_id = struct.unpack_from('<I', data, pos + 8)[0]
        blocks[block_id] = data[pos + 12:pos + 8 + plen]
        pos += 8 + plen
    certs = []
    for block_id in (0x7109871A, 0xF05368C0):
        value = blocks.get(block_id)
        if not value:
            continue
        p = 4
        signers_len = struct.unpack_from('<I', value, 0)[0]
        signers_end = p + signers_len
        while p < signers_end:
            signer_len = struct.unpack_from('<I', value, p)[0]
            p += 4
            signer_end = p + signer_len
            q = p + 4
            digests_len = struct.unpack_from('<I', value, q)[0]
            q += 4 + digests_len
            certs_len = struct.unpack_from('<I', value, q)[0]
            q += 4
            certs_end = q + certs_len
            while q < certs_end:
                c_len = struct.unpack_from('<I', value, q)[0]
                q += 4
                certs.append(value[q:q + c_len])
                q += c_len
            p = signer_end
    return certs


def cert_details(der):
    handle = tempfile.NamedTemporaryFile(delete=False, suffix='.der')
    handle.write(der)
    handle.close()
    try:
        out = subprocess.run(
            ['openssl', 'x509', '-inform', 'DER', '-in', handle.name, '-noout', '-subject', '-fingerprint', '-sha256'],
            capture_output=True, text=True,
        ).stdout
    finally:
        os.unlink(handle.name)
    subject = ''
    fingerprint = ''
    for line in out.splitlines():
        line = line.strip()
        if line.startswith('subject='):
            subject = line[len('subject='):].strip()
        elif line.startswith('sha256 Fingerprint='):
            fingerprint = line[len('sha256 Fingerprint='):].strip().upper()
    return subject, fingerprint


def locales(arsc):
    found = set()
    off = 12
    while off + 8 <= len(arsc):
        chunk_type, header_size, size = struct.unpack_from('<HHI', arsc, off)
        if size == 0:
            break
        if chunk_type == 0x0001:
            off += size
            continue
        if chunk_type == 0x0200:
            off += header_size
            continue
        if chunk_type == 0x0201:
            language = arsc[off + 28:off + 30]
            if language[:1].isalpha():
                found.add(language.decode('ascii', 'replace'))
        off += size
    return sorted(found)


def dex_class_descriptors(blob):
    def header(field):
        return struct.unpack_from('<I', blob, field)[0]
    strings_off = header(60)
    types_size, types_off = header(64), header(68)
    classes_size, classes_off = header(96), header(100)

    def read_string(index):
        offset = struct.unpack_from('<I', blob, strings_off + index * 4)[0]
        _chars, pos = _uleb(blob, offset)
        end = blob.index(b'\x00', pos)
        return blob[pos:end].decode('utf-8', 'replace')

    types = [read_string(struct.unpack_from('<I', blob, types_off + i * 4)[0]) for i in range(types_size)]
    return [types[struct.unpack_from('<I', blob, classes_off + i * 32)[0]] for i in range(classes_size)]


def dex_markers(dex_blobs, markers):
    found = {name: [] for name in markers}
    for blob in dex_blobs:
        for descriptor in dex_class_descriptors(blob):
            for name, prefix in markers.items():
                if descriptor.startswith(prefix):
                    found[name].append(descriptor)
    return found


def main(path):
    size = os.path.getsize(path)
    with open(path, 'rb') as handle:
        sha256 = hashlib.sha256(handle.read()).hexdigest()

    with zipfile.ZipFile(path) as archive:
        manifest = archive.read('AndroidManifest.xml')
        arsc = archive.read('resources.arsc')
        dex = [archive.read(n) for n in archive.namelist() if n.endswith('.dex')]

    elements = parse_axml(manifest)
    attrs = next(a for name, a in elements if name == 'manifest')

    certs = signing_certs(path)
    subject, fingerprint = cert_details(certs[0]) if certs else ('(none)', '(none)')

    markers = dex_markers(dex, {
        'video player': 'Lorg/skepsun/kototoro/video/',
        'novel reader': 'Lorg/skepsun/kototoro/reader/novel/',
        'translation': 'Lorg/skepsun/kototoro/reader/translate/',
        'notes screen': 'Lorg/skepsun/kototoro/notes/ui/',
        'image upscaling': 'Lorg/skepsun/kototoro/reader/domain/ReaderSuperResolutionManager',
    })

    languages = locales(arsc)

    rows = [
        ('file', os.path.basename(path)),
        ('size', '%d bytes (%.1f MB)' % (size, size / 1024 / 1024)),
        ('sha256', sha256),
        ('package', str(attrs.get('package'))),
        ('versionName', str(attrs.get('versionName'))),
        ('versionCode', str(attrs.get('versionCode'))),
        ('signer subject', subject),
        ('signer sha256', fingerprint),
        ('languages in resources', ', '.join(languages) if languages else '(default only)'),
        ('dex files', str(len(dex))),
    ]
    for key, descriptors in markers.items():
        sample = ''
        if descriptors:
            sample = ' e.g. ' + ', '.join(sorted(d[1:-1].replace('/', '.') for d in descriptors)[:3])
        rows.append(('classes: %s' % key, '%d%s' % (len(descriptors), sample)))

    print('| check | value |')
    print('| --- | --- |')
    for key, value in rows:
        print('| %s | %s |' % (key, value))
    print()

    problems = []
    if attrs.get('package') != EXPECTED_PACKAGE:
        problems.append('package is %s, expected %s' % (attrs.get('package'), EXPECTED_PACKAGE))
    if str(attrs.get('versionName')) != EXPECTED_VERSION_NAME:
        problems.append('versionName is %s, expected %s' % (attrs.get('versionName'), EXPECTED_VERSION_NAME))
    if str(attrs.get('versionCode')) != str(EXPECTED_VERSION_CODE):
        problems.append('versionCode is %s, expected %s' % (attrs.get('versionCode'), EXPECTED_VERSION_CODE))
    if fingerprint.replace(' ', '') != EXPECTED_CERT_SHA256.replace(' ', ''):
        problems.append('signer certificate does not match the key KoTo Lite ships with')
    if set(languages) - {'en', 'ar'}:
        problems.append('extra languages present: %s' % sorted(set(languages) - {'en', 'ar'}))
    if len(markers['translation']) > 0:
        problems.append('translation classes still present (%d)' % len(markers['translation']))
    if len(markers['video player']) > 20:
        problems.append('video player classes still present (%d)' % len(markers['video player']))
    if len(markers['novel reader']) > 20:
        problems.append('novel reader classes still present (%d)' % len(markers['novel reader']))
    if not markers['notes screen']:
        problems.append('notes screen classes missing')

    if problems:
        print('### checks that did not pass')
        for problem in problems:
            print('- %s' % problem)
        print()
        print('RESULT: FAIL')
        return 1
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
