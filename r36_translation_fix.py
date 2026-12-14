#!/usr/bin/env python3
"""KoTo Lite r36: the queue's translation requests.

r35's timings put 70% of a page's time in the translation step: one HTTP request per bubble through
a three-step ladder, so a throttled burst cost three requests per bubble and a single bubble could
sit for seconds. A page's bubbles now go out in one request, gtx is set aside for a couple of
minutes the first time it refuses instead of being retried bubble by bubble, and answers are
remembered by text across the whole queue. A page that was read and had no usable text is settled,
so a chapter with picture-only pages can reach done and the queue stops re-downloading them.
"""
import re
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
CLIENT = PKG + '/GoogleTranslateClient.kt'
ENGINE = PKG + '/PageTranslationEngine.kt'
CACHE = PKG + '/TranslateCache.kt'
RUNNER = PKG + '/TranslateRunner.kt'
STATUS = PKG + '/ChapterTranslationStatus.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r36: ' + message)
    sys.exit(1)


def read(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def need(path, fragment):
    if fragment not in read(path):
        die('%s: missing %r' % (path, fragment))


# Everything this build builds on has to be there first.
need(RUNNER, 'PAGE_WORKERS')
need(RUNNER, 'preloaded')
need(CLIENT, 'fun translateBatch(')
need(CLIENT, 'TEXTS_PER_REQUEST')
need(ENGINE, 'GoogleTranslateClient.translateBatch')
need(CACHE, 'fun markNoText(')
need(CACHE, 'fun hasNoText(')
need(RUNNER, 'store.markNoText(page.id)')
need(STATUS, 'A page that was read and had no text is settled')

# versionCode
text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1321':
    die('versionCode is %s, expected 1321 from r35' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1322', 1))

print('r36: one translate request per page, text cache, settled no-text pages, versionCode 1322')
