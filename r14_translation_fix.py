#!/usr/bin/env python3
"""KoTo Lite r14: translate a whole chapter for offline reading.

The chapter action, the pinned store and the queue live in the sources r6 copies. This step adds
the one thing that has to change in the reader pipeline: a page is only held back waiting for its
translation when the phone actually has a network, so an offline page draws the original at once
instead of waiting or showing an error.
"""
import sys

PIPELINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r14: ' + message)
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


# offline: no network means no wait and no error, the original page is drawn immediately
rep(PIPELINE,
    '            if (shown == null &&\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context)\n'
    '            ) {\n',
    '            if (shown == null &&\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context) &&\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.isOnline(context)\n'
    '            ) {\n')

# versionCode 1299 (r13) -> 1300
rep(GRADLE, '\t\tversionCode = 1299', '\t\tversionCode = 1300')

print('r14: chapter translation, pinned store, offline draw, versionCode 1300')
