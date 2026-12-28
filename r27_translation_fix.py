#!/usr/bin/env python3
"""KoTo Lite r27: he can bring his own font file.

The translation settings gain a picker that copies a font from his storage into the app's own
folder and draws the translation with it. Nothing is bundled or redistributed.
"""
import sys

GRADLE = 'app/build.gradle'


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        print('r27: %s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:60], found))
        sys.exit(1)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


rep(GRADLE, '\t\tversionCode = 1312', '\t\tversionCode = 1313')

print('r27: his own font file, versionCode 1313')
