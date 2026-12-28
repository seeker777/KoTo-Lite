#!/usr/bin/env python3
"""KoTo Lite r15: translate chapters from the chapter list, one tap or many at once.

The chapter list already draws a translate button per row and a translate action for a selection,
but nothing was behind them. This wires both to the chapter translator, and shows each chapter's
state on its row.
"""
import sys

BASE = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/ChaptersPagesViewModel.kt'
VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r15: ' + message)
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


# 1. the chapters view model gets a translate entry point
rep(BASE,
    '    fun getContentOrNull(): Content? = mangaDetails.value?.toContent()\n',
    '    fun getContentOrNull(): Content? = mangaDetails.value?.toContent()\n'
    '\n'
    '    /** Translate these chapters, one after another. Overridden by the details view model. */\n'
    '    open fun translateChapters(chapterIds: Collection<Long>) = Unit\n')

# 2. the details view model does the work
rep(VM,
    '    @ApplicationContext private val context: Context,\n',
    '    @ApplicationContext private val context: Context,\n'
    '    private val translatePageLoader: org.skepsun.kototoro.reader.domain.PageLoader,\n'
    '    private val translateChaptersLoader: org.skepsun.kototoro.reader.domain.ChaptersLoader,\n')

rep(VM,
    '    private fun String?.normalizedImageUrl(): String? {\n',
    '''    override fun translateChapters(chapterIds: Collection<Long>) {
        val details = mangaDetails.value ?: return
        val ids = chapterIds.toList()
        if (ids.isEmpty()) return
        val ordered = details.allChapters.filter { it.id in ids }.map { it.id }
        if (ordered.isEmpty()) return
        viewModelScope.launch {
            translateChaptersLoader.init(details)
            for (chapterId in ordered) {
                if (org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.isDone(chapterId)) continue
                val loaded = runCatching { translateChaptersLoader.loadSingleChapter(chapterId) }.getOrDefault(false)
                if (!loaded) continue
                val pages = translateChaptersLoader.getPages(chapterId)
                if (pages.isEmpty()) continue
                org.skepsun.kototoro.reader.mangatranslate.TranslateRunner
                    .translateChapterPages(context, translatePageLoader, chapterId, pages)
            }
        }
    }

    private fun String?.normalizedImageUrl(): String? {
''')

# 3. the chapter list: per-row translate, translate for the selection, and the row state
rep(ROOT,
    '        onItemTranslate = null,\n',
    '        onItemTranslate = { item, _ -> viewModel.translateChapters(listOf(item.chapter.id)) },\n')

rep(ROOT,
    '                canPrepareSuperResolution = isImageContent && settings.isReaderSuperResolutionEnabled,\n',
    '                canPrepareSuperResolution = isImageContent && settings.isReaderSuperResolutionEnabled,\n'
    '                canTranslate = true,\n'
    '                canCancelTranslation = org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .chapterState.value?.running == true,\n'
    '                onTranslate = {\n'
    '                    viewModel.translateChapters(selectedIds.toSet())\n'
    '                    selectedItemIds.clear()\n'
    '                },\n'
    '                onCancelTranslation = {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.cancelChapter()\n'
    '                },\n')

# the row state comes from the shared chapter status, primed from what is stored on the phone
rep(ROOT,
    '        ChaptersScreen(\n'
    '            requestInitialFocus = requestInitialFocus,\n'
    '            items = collapsedChapters,\n',
    '        val translationStatus by org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus\n'
    '            .flow.collectAsStateWithLifecycle(initialValue = emptyMap())\n'
    '        LaunchedEffect(collapsedChapters.size) {\n'
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.prime(\n'
    '                context,\n'
    '                collapsedChapters.filterIsInstance<ChapterListItem>().map { it.chapter.id },\n'
    '            )\n'
    '        }\n'
    '        val itemsWithTranslation = remember(collapsedChapters, translationStatus) {\n'
    '            if (translationStatus.isEmpty()) {\n'
    '                collapsedChapters\n'
    '            } else {\n'
    '                collapsedChapters.map { item ->\n'
    '                    if (item !is ChapterListItem) return@map item\n'
    '                    val status = translationStatus[item.chapter.id] ?: return@map item\n'
    '                    item.copy(\n'
    '                        isTranslated = status.state == '
    'org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.State.DONE,\n'
    '                        translationProgress = status.progress,\n'
    '                    )\n'
    '                }\n'
    '            }\n'
    '        }\n'
    '        ChaptersScreen(\n'
    '            requestInitialFocus = requestInitialFocus,\n'
    '            items = itemsWithTranslation,\n')

# 4. versionCode 1300 (r14) -> 1301
rep(GRADLE, '\t\tversionCode = 1300', '\t\tversionCode = 1301')

print('r15: chapter list translation wired, versionCode 1301')
