#!/usr/bin/env python3
"""KoTo Lite r21: the Arabic is drawn legibly, and an unreadable block is left alone.

The renderer, the cache and the runner carry the change; this only moves the version on.
"""
import sys

GRADLE = 'app/build.gradle'


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        print('r21: %s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:60], found))
        sys.exit(1)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


rep(GRADLE, '\t\tversionCode = 1306', '\t\tversionCode = 1307')

print('r21: legible Arabic renderer, redraw of older pages, versionCode 1307')
