#!/usr/bin/env python3
"""KoTo Lite r33: a queue of chapters keeps its foreground service.

The service used to stop at the end of every chapter, so from the second chapter of a queue the
work had no foreground service and no wake lock, and Android froze the app as soon as it went to
the background. One service and one wake lock now cover the whole queue, the queue runs on the
translator's own scope, and the wake lock is refreshed as chapters move on.
"""
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
RUNNER = PKG + '/TranslateRunner.kt'
SERVICE = PKG + '/TranslateService.kt'
DETAILS = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
GRADLE = 'app/build.gradle'

OLD_QUEUE = '''    override fun translateChapters(chapterIds: Collection<Long>) {
        val details = mangaDetails.value ?: return
        val ids = chapterIds.toList()
        if (ids.isEmpty()) return
        val ordered = details.allChapters.filter { it.id in ids }.map { it.id }
        if (ordered.isEmpty()) return
        viewModelScope.launch {
            translateChaptersLoader.init(details)
            for (chapterId in ordered) {
                if (org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.isDone(chapterId)) continue
                // One chapter that will not translate must never stop the ones after it.
                try {
                    val loaded = runCatching {
                        translateChaptersLoader.loadSingleChapter(chapterId)
                    }.getOrDefault(false)
                    if (!loaded) continue
                    val pages = runCatching { translateChaptersLoader.getPages(chapterId) }
                        .getOrDefault(emptyList())
                    if (pages.isEmpty()) continue
                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner
                        .translateChapterPages(
                            context,
                            translatePageLoader,
                            chapterId,
                            pages,
                            notify = ordered.size == 1,
                            mangaId = details.id,
                        )
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (e: Throwable) {
                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                        "chapter skipped chapter=$chapterId: ${e.message ?: e::class.java.simpleName}",
                    )
                }
            }
        }
    }
'''

NEW_QUEUE = '''    override fun translateChapters(chapterIds: Collection<Long>) {
        val details = mangaDetails.value ?: return
        val ids = chapterIds.toList()
        if (ids.isEmpty()) return
        val ordered = details.allChapters.filter { it.id in ids }.map { it.id }
        if (ordered.isEmpty()) return
        // The page lists are read here, while this screen is still alive. The queue itself then
        // runs on the translator's own scope, so leaving the screen cannot cancel it and the
        // foreground service it starts is never dropped between two chapters.
        viewModelScope.launch {
            translateChaptersLoader.init(details)
            val batch = ordered.mapNotNull { chapterId ->
                if (org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.isDone(chapterId)) {
                    return@mapNotNull null
                }
                val loaded = runCatching {
                    translateChaptersLoader.loadSingleChapter(chapterId)
                }.getOrDefault(false)
                if (!loaded) {
                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                        "chapter skipped chapter=$chapterId: could not load",
                    )
                    return@mapNotNull null
                }
                val pages = runCatching { translateChaptersLoader.getPages(chapterId) }
                    .getOrDefault(emptyList())
                if (pages.isEmpty()) {
                    null
                } else {
                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner
                        .ChapterBatch(chapterId, pages)
                }
            }
            if (batch.isEmpty()) return@launch
            org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.translateChapters(
                context,
                translatePageLoader,
                details.id,
                batch,
            )
        }
    }
'''


def die(message):
    print('r33: ' + message)
    sys.exit(1)


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:80], found))
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


def need(path, needle):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    if needle not in text:
        die('%s: missing %r' % (path, needle))


# 1. the queue work arrived with the copied package
need(RUNNER, 'fun translateChapters(')
need(RUNNER, 'fun isQueueActive(): Boolean')
need(RUNNER, '&& !isQueueActive()')
need(SERVICE, 'const val WAKE_LOCK_MS')
need(SERVICE, 'foreground start refused')
need(SERVICE, 'TranslateRunner.isQueueActive()')
need(SERVICE, 'state.chapterIndex, state.chapterCount')
need(PKG + '/TranslateProgressNotifier.kt', 'الفصل $chapterIndex من $chapterCount')
need(RUNNER, 'chapterIndex = index + 1')

# 2. the chapter list hands the whole selection to the queue in one go
rep(DETAILS, OLD_QUEUE, NEW_QUEUE)

# 3. versionCode 1318 (r32) -> 1319
rep(GRADLE, '\t\tversionCode = 1318', '\t\tversionCode = 1319')

print('r33: one foreground service per queue, versionCode 1319')
