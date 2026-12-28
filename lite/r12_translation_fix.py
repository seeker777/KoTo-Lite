#!/usr/bin/env python3
"""KoTo Lite r12: one bubble, one sentence, one block.

ML Kit splits a bubble into several blocks when the line spacing changes, and each half was being
translated and laid out on its own, which cut sentences in half and left the text hugging the top of
the bubble. The OCR step now groups lines into one paragraph per bubble and translates that whole
string, so the Arabic is one wrapped, centred paragraph fitted to the bubble. The cache version is
bumped, so pages rendered by the old code are dropped instead of shown again.
"""
import sys

GRADLE = 'app/build.gradle'


def die(message):
    print('r12: ' + message)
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


# the OCR grouping, the renderer and the cache version live in the sources the r6 step copies
# versionCode 1297 (r11) -> 1298
rep(GRADLE, '\t\tversionCode = 1297', '\t\tversionCode = 1298')

print('r12: one paragraph per bubble, cache version bumped, versionCode 1298')
