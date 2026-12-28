#!/usr/bin/env python3
"""KoTo Lite r23: the sweep only sweeps pictures, so a translated chapter keeps its mark.

The cache carries the change; this only moves the version on.
"""
import sys

GRADLE = 'app/build.gradle'


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        print('r23: %s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:60], found))
        sys.exit(1)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'

# 0. the rebuild is declared on the view model the chapter list holds, and implemented by the details one
rep('app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/ChaptersPagesViewModel.kt',
    '    open fun translateChapters(chapterIds: Collection<Long>) = Unit\n',
    '    open fun translateChapters(chapterIds: Collection<Long>) = Unit\n'
    '\n'
    '    /** Rebuilds the translated marks from what is already stored. Overridden by the details view model. */\n'
    '    open fun rebuildTranslationMarks(chapterIds: Collection<Long>) = Unit\n')

# 1. once after the update, the chapter marks are rebuilt from the pages that are already stored
rep(VM,
    '    private fun String?.normalizedImageUrl(): String? {\n',
    '''    /**
     * Rebuilds the translated marks of the chapters on screen from the pages already stored, so a
     * chapter translated before the sweep fix shows as translated again without being touched.
     */
    override fun rebuildTranslationMarks(chapterIds: Collection<Long>) {
        if (chapterIds.isEmpty()) return
        if (org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isRebuildDone(context)) return
        val details = mangaDetails.value ?: return
        val ids = details.allChapters.filter { it.id in chapterIds }.map { it.id }
        if (ids.isEmpty()) return
        org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.setRebuildDone(context)
        viewModelScope.launch {
            translateChaptersLoader.init(details)
            for (chapterId in ids) {
                if (org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus
                        .isDone(chapterId)
                ) {
                    continue
                }
                try {
                    val loaded = runCatching {
                        translateChaptersLoader.loadSingleChapter(chapterId)
                    }.getOrDefault(false)
                    if (!loaded) continue
                    val pages = runCatching { translateChaptersLoader.getPages(chapterId) }
                        .getOrDefault(emptyList())
                    if (pages.isEmpty()) continue
                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner
                        .rebuildChapter(context, chapterId, pages.map { it.id })
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (e: Throwable) {
                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                        "rebuild skipped chapter=$chapterId: ${e.message ?: e::class.java.simpleName}",
                    )
                }
            }
        }
    }

    private fun String?.normalizedImageUrl(): String? {
''')

# 2. the chapter list runs it after priming, so the marks are there when the rows are drawn
rep(ROOT,
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus\n'
    '                .reconcile(context, chapterIds)\n',
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus\n'
    '                .reconcile(context, chapterIds)\n'
    '            viewModel.rebuildTranslationMarks(chapterIds)\n')

PIPELINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt'

# 3. a page draws at once: the wait for a translation is removed, and the existing collector
# swaps the translation in when it lands
rep(PIPELINE,
    'withTimeoutOrNull(1500L)',
    'withTimeoutOrNull(0L)')

rep(GRADLE, '\t\tversionCode = 1308', '\t\tversionCode = 1309')

print('r23: the sweep keeps chapter markers and page lists, versionCode 1309')
