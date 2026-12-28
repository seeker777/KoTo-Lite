#!/usr/bin/env python3
"""KoTo Lite r35: the chapter queue's throughput.

A chapter of 48 pages took five minutes in the queue while reading the same pages felt instant. The
work per page was the same in both paths; the queue simply never overlapped it: two pages at a time
with a barrier between pairs, the page image downloaded on the critical path, the tiles of a tall
strip read one after another, and the repository plus the spacing decision resolved on every page.
This opens the queue up: tiles read side by side, three pages in flight with one image fetched
ahead, one resolution per queue, images going into the page cache, and per-phase timings in the
trail so the next slow report can be read instead of guessed at.
"""
import re
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
RUNNER = PKG + '/TranslateRunner.kt'
ENGINE = PKG + '/PageTranslationEngine.kt'
OCR = PKG + '/MlKitOcrEngine.kt'
FETCHER = PKG + '/TranslatePageFetcher.kt'
STORE = PKG + '/TranslateStore.kt'
SETTINGS = PKG + '/TranslateSettingsActivity.kt'
SLOWDOWN = 'app/src/main/kotlin/org/skepsun/kototoro/download/ui/worker/DownloadSlowdownDispatcher.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r35: ' + message)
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


def need(path, fragment):
    if fragment not in read(path):
        die('%s: missing %r' % (path, fragment))


# The r34 queue has to be in place: this script only changes how it runs.
need(RUNNER, 'fun translateChapters(')
need(RUNNER, 'queueAborted')
need(RUNNER, 'PAGE_WORKERS')
need(RUNNER, 'preloaded')
need(ENGINE, 'TILE_CONCURRENCY')
need(OCR, 'OCR_CONCURRENCY')
need(FETCHER, 'class TranslatePageFetcher')
need(FETCHER, 'sessionFor')
need(STORE, 'fun timing(')
need(SETTINGS, 'نسخ سجل الترجمة')

# The fetcher resolves the spacing decision once per queue, so the dispatcher has to answer it.
rep(
    SLOWDOWN,
    '    private fun isSlowdownEnabled(source: ContentSource): Boolean =\n',
    '    /** Whether this source is spaced out at all, so a caller can resolve it once per queue. */\n'
    '    fun isEnabled(source: ContentSource): Boolean = isSlowdownEnabled(source)\n'
    '\n'
    '    private fun isSlowdownEnabled(source: ContentSource): Boolean =\n',
)

# versionCode
text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1320':
    die('versionCode is %s, expected 1320 from r34' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1321', 1))

print('r35: three pages in flight, tiles side by side, timings in the trail, versionCode 1321')
