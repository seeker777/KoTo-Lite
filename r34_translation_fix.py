#!/usr/bin/env python3
"""KoTo Lite r34: a chapter queue that does not depend on the screen that started it.

The queue fetched its pages through the details screen's activity-scoped PageLoader. When that
screen went away (a tap on the notification cleared the task, or Android reclaimed it) the loader's
scope was cancelled and every page failed, so chapters finished with nothing translated while the
notification walked through them. The queue now fetches the page itself when the loader cannot,
stops honestly when a chapter cannot load a single page, numbers only the chapters that run, and
its notification opens the app without finishing the chapter list.
"""
import re
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
DETAILS = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r34: ' + message)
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


# The r33 queue has to be in place: this script only adds to it.
need(PKG + '/TranslateRunner.kt', 'fun translateChapters(')
need(PKG + '/TranslateRunner.kt', 'queueAborted')
need(PKG + '/TranslatePageFetcher.kt', 'class TranslatePageFetcher')
need(PKG + '/TranslateProgressNotifier.kt', 'queueBase')

# 1. the details screen hands the queue an app-scoped way to fetch pages
rep(
    DETAILS,
    '    private val translateChaptersLoader: org.skepsun.kototoro.reader.domain.ChaptersLoader,\n',
    '    private val translateChaptersLoader: org.skepsun.kototoro.reader.domain.ChaptersLoader,\n'
    '    private val translatePageFetcher:\n'
    '        org.skepsun.kototoro.reader.mangatranslate.TranslatePageFetcher,\n',
)

# 2. the queue gets the source and the fetcher, so it can outlive this screen
rep(
    DETAILS,
    '''            org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.translateChapters(
                context,
                translatePageLoader,
                details.id,
                batch,
            )
''',
    '''            org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.translateChapters(
                context,
                translatePageLoader,
                details.id,
                batch,
                details.toContent().source,
                translatePageFetcher,
            )
''',
)

# 3. versionCode
text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1319':
    die('versionCode is %s, expected 1319 from r33' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1320', 1))

print('r34: queue fetches its own pages, versionCode 1320')
