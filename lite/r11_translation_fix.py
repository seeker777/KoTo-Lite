#!/usr/bin/env python3
"""KoTo Lite r11: the Arabic sits properly inside its bubble.

The renderer now paints an opaque patch that covers the whole text block with a margin, centres
the text horizontally and vertically inside the block with padding, and picks the largest size
that fits instead of a fixed small one. The trail keeps the block rect and the size used.
"""
import sys

GRADLE = 'app/build.gradle'


def die(message):
    print('r11: ' + message)
    sys.exit(1)


def read(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    write(path, text.replace(old, new))


# the renderer and the runner changes live in the sources the r6 step copies
# versionCode 1296 (r10) -> 1297
rep(GRADLE, '\t\tversionCode = 1296', '\t\tversionCode = 1297')

print('r11: opaque bubble patch, centred text, largest fitting size, versionCode 1297')
