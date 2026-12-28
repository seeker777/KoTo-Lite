#!/usr/bin/env python3
"""KoTo Lite r26: the font and size of the translated Arabic are his choice.

Two open-licensed Arabic faces are bundled (Almarai Bold and Amiri Bold, both SIL OFL) beside the
system default, with three size steps. The renderer takes both, and the render version moves on so
pages drawn with the old face are redrawn from their stored translation.
"""
import sys

GRADLE = 'app/build.gradle'


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        print('r26: %s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:60], found))
        sys.exit(1)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


rep(GRADLE, '\t\tversionCode = 1311', '\t\tversionCode = 1312')

print('r26: font and size choice, versionCode 1312')
