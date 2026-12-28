#!/usr/bin/env python3
"""KoTo Lite r24: clearing one chapter's translation is where the other chapter actions are.

The selection bar, which is what a long press on a chapter brings up, gains a clear-translation
action for the selected chapters that have one. A page that fails to open leaves a line in the
trail naming the page and the error, so the reader's own failure can be traced from a screenshot.
"""
import sys

STATE = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterSelectionUiState.kt'
DOCK = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsDock.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
PIPELINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt'
STRINGS = 'app/src/main/res/values/strings.xml'
GRADLE = 'app/build.gradle'


def die(message):
    print('r24: ' + message)
    sys.exit(1)


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


# 1. the selection state carries the action
rep(STATE,
    '    val canCancelTranslation: Boolean = false,\n',
    '    val canCancelTranslation: Boolean = false,\n'
    '    val canClearTranslation: Boolean = false,\n')

rep(STATE,
    '    val onCancelTranslation: () -> Unit = {},\n',
    '    val onCancelTranslation: () -> Unit = {},\n'
    '    val onClearTranslation: () -> Unit = {},\n')

# 2. and the bar shows it, next to translate and cancel
rep(DOCK,
    '                if (state.canCancelTranslation) {\n',
    '                if (state.canClearTranslation) {\n'
    '                    ChapterSelectionActionButton(onClick = state.onClearTranslation) {\n'
    '                        Icon(\n'
    '                            painter = rememberSafePainter(R.drawable.ic_delete),\n'
    '                            contentDescription = stringResource(R.string.clear_chapter_translation),\n'
    '                        )\n'
    '                    }\n'
    '                }\n'
    '                if (state.canCancelTranslation) {\n')

# 3. a label for it
rep(STRINGS,
    '    <string name="cancel_translation">',
    '    <string name="clear_chapter_translation">Clear translation</string>\n'
    '    <string name="cancel_translation">')

# 4. the chapter list offers it for a selection that has a translation, and clears those chapters
rep(ROOT,
    '                canCancelTranslation = org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .chapterState.value?.running == true,\n',
    '                canCancelTranslation = org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .chapterState.value?.running == true,\n'
    '                canClearTranslation = selectedIds.any { id ->\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus\n'
    '                        .hasTranslation(id)\n'
    '                },\n')

rep(ROOT,
    '                onCancelTranslation = {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.cancelChapter()\n'
    '                },\n',
    '                onCancelTranslation = {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.cancelChapter()\n'
    '                },\n'
    '                onClearTranslation = {\n'
    '                    selectedIds.toList().forEach { id ->\n'
    '                        org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                            .clearChapter(context, id)\n'
    '                    }\n'
    '                    selectedItemIds.clear()\n'
    '                },\n')

# 5. a page that will not open leaves a line in the trail
rep(PIPELINE,
    '        emit(ComposeReaderImageState.Failed(original = null, cause = error))\n',
    '        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(\n'
    '            "page failed page=${page.id}: ${error.message ?: error::class.java.simpleName}",\n'
    '        )\n'
    '        emit(ComposeReaderImageState.Failed(original = null, cause = error))\n')

# 5b. and the overflow menu of the selection bar, which is where he actually looked
rep(DOCK,
    '    val hasOverflowActions = state.canBookmark || state.canMarkCurrent || '
    'state.canPrepareSuperResolution\n',
    '    val hasOverflowActions = state.canBookmark || state.canMarkCurrent ||\n'
    '        state.canPrepareSuperResolution || state.canTranslate || state.canClearTranslation\n')

rep(DOCK,
    '                            if (state.canMarkCurrent) {\n',
    '                            if (state.canTranslate) {\n'
    '                                CompactDropdownMenuItem(\n'
    '                                    text = { Text(stringResource(R.string.translate_chapter)) },\n'
    '                                    leadingIcon = {\n'
    '                                        Icon(\n'
    '                                            painter = rememberSafePainter(R.drawable.ic_translate),\n'
    '                                            contentDescription = null,\n'
    '                                        )\n'
    '                                    },\n'
    '                                    onClick = {\n'
    '                                        isMoreExpanded = false\n'
    '                                        state.onTranslate()\n'
    '                                    },\n'
    '                                )\n'
    '                            }\n'
    '                            if (state.canClearTranslation) {\n'
    '                                CompactDropdownMenuItem(\n'
    '                                    text = { Text(stringResource(R.string.clear_chapter_translation)) },\n'
    '                                    leadingIcon = {\n'
    '                                        Icon(\n'
    '                                            painter = rememberSafePainter(R.drawable.ic_delete),\n'
    '                                            contentDescription = null,\n'
    '                                        )\n'
    '                                    },\n'
    '                                    onClick = {\n'
    '                                        isMoreExpanded = false\n'
    '                                        state.onClearTranslation()\n'
    '                                    },\n'
    '                                )\n'
    '                            }\n'
    '                            if (state.canMarkCurrent) {\n')

# 6. a downloaded chapter whose files are gone reads from the source instead of dead-ending
LOADER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/domain/ChaptersLoader.kt'

rep(LOADER,
    '            chapter.isLocalPageSource() -> {\n'
    '                org.skepsun.kototoro.local.data.input.LocalContentParser(\n'
    '                    android.net.Uri.parse(chapter.url),\n'
    '                ).getPages(chapter)\n'
    '            }\n',
    '            chapter.isLocalPageSource() -> {\n'
    '                // A downloaded chapter whose files are gone must not dead-end the reader: read\n'
    '                // the local copy while it is still there, otherwise go back to the source.\n'
    '                val local = runCatching {\n'
    '                    org.skepsun.kototoro.local.data.input.LocalContentParser(\n'
    '                        android.net.Uri.parse(chapter.url),\n'
    '                    ).getPages(chapter)\n'
    '                }.getOrDefault(emptyList())\n'
    '                if (local.isNotEmpty()) {\n'
    '                    local\n'
    '                } else {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(\n'
    '                        "local chapter missing chapter=${chapter.id}, reading from the source",\n'
    '                    )\n'
    '                    mangaRepositoryFactory.create(chapter.source).getPages(chapter)\n'
    '                }\n'
    '            }\n')

# 7. versionCode 1309 (r23) -> 1310
rep(GRADLE, '\t\tversionCode = 1309', '\t\tversionCode = 1310')

print('r24: clear translation in the selection bar, page failures traced, versionCode 1310')
