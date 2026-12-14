#!/usr/bin/env python3
"""KoTo Lite r37: the reader's pages never wait for a queue.

r35 raised the page gate to three and gave OCR two concurrent clients, but that gate was shared by
the reader and by chapter runs, and the OCR gate served prefetched pages ahead of the page the user
is looking at. Now the reader keeps its own two slots, a chapter run has its own three, a page on
screen goes in front of prefetched work at the OCR gate, and each page's timing line says how long
it waited for a slot, so a slow page can be attributed instead of guessed at.
"""
import re
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
RUNNER = PKG + '/TranslateRunner.kt'
OCR = PKG + '/MlKitOcrEngine.kt'
ENGINE = PKG + '/PageTranslationEngine.kt'
FACE = PKG + '/OcrEngine.kt'
CACHE = PKG + '/TranslateCache.kt'
STATUS = PKG + '/ChapterTranslationStatus.kt'
DETAILS = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
DIALOGS = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsMenuDialogs.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r37: ' + message)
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


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    write(path, text.replace(old, new))


need(RUNNER, 'PAGE_WORKERS')
need(RUNNER, 'readerPages')
need(RUNNER, 'queuePages')
need(RUNNER, 'wait=${waitMs}')
need(RUNNER, 'queued = true')
need(OCR, 'PriorityGate')
need(OCR, 'suspend fun acquire(priority: Boolean)')
need(ENGINE, 'priority: Boolean = false')
need(FACE, 'priority: Boolean = false')
need(CACHE, 'fun storedKeys(pageIds: List<Long>)')
need(CACHE, 'fun settledPages(pageIds: List<Long>)')
need(CACHE, 'fun hasManifest(chapterId: Long)')
need(STATUS, 'private val checked = ConcurrentHashMap.newKeySet<Long>()')
need(STATUS, 'cache.storedKeys(pages)')

# 4. the one-time rebuild only asks for the chapters that actually have a stored page list
REBUILD_HEAD = '''        viewModelScope.launch {
            translateChaptersLoader.init(details)
            for (chapterId in ids) {
'''
REBUILD_HEAD_NEW = '''        viewModelScope.launch {
            translateChaptersLoader.init(details)
            // A chapter with no stored page list has nothing to rebuild, and asking the source for
            // its pages anyway turned one details screen into hundreds of requests.
            val marks = org.skepsun.kototoro.reader.mangatranslate.TranslateCache(context)
            for (chapterId in ids) {
                if (!marks.hasManifest(chapterId)) continue
'''
rep(DETAILS, REBUILD_HEAD, REBUILD_HEAD_NEW)

# 5. a details load in flight shows as loading on the dock button, whatever the reading history says
rep(
    DIALOGS,
    '    val isChaptersLoading = isLoading && (historyInfo.totalChapters <= 0 || historyInfo.isChapterMissing)\n',
    '    // A load in flight always reads as loading. A stored chapter count used to hide it, so a\n'
    '    // slow details screen looked frozen with "-" where the chapter count goes.\n'
    '    val isChaptersLoading = isLoading\n',
)

text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1322':
    die('versionCode is %s, expected 1322 from r36' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1323', 1))

print('r37: separate gates, reader-first OCR, wait timing, a store scan that costs one directory read')
