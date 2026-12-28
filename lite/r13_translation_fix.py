#!/usr/bin/env python3
"""KoTo Lite r13: an AI engine with the user's own key, and hybrid mode on top of the fast one.

Gemini by default (gemini-3.5-flash-lite, the current replacement for 2.5-flash) or any
OpenAI-compatible endpoint. The key lives in the app's own preferences and never in the build.
Hybrid draws the keyless translation first and swaps in the AI page when it lands; with no key
entered everything behaves exactly as r12.
"""
import sys

GRADLE = 'app/build.gradle'


def die(message):
    print('r13: ' + message)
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


# the AI engine, the settings screen and the runner changes live in the sources r6 copies
# versionCode 1298 (r12) -> 1299
rep(GRADLE, '\t\tversionCode = 1298', '\t\tversionCode = 1299')

print('r13: AI engine with your own key, hybrid mode, versionCode 1299')
