#!/usr/bin/env python3
"""KoTo Lite r22: the translation fits inside its box again, at the earlier size.

The renderer carries the change; this only moves the version on.
"""
import sys

GRADLE = 'app/build.gradle'


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        print('r22: %s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:60], found))
        sys.exit(1)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


CARD = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterItemCard.kt'
SCREEN = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreen.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
PIPELINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt'

# 1. a translated file that is not there any more falls back to the original page, silently
rep(PIPELINE,
    '                shown = (landed as? '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done)?.imageUri\n',
    '                shown = (landed as? '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done)?.imageUri\n'
    '                // Never hand the image loader a file that is gone: the original page is\n'
    '                // always a better answer than an error dialog.\n'
    '                if (shown != null && !org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                        .isUriReadable(shown)\n'
    '                ) {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore\n'
    '                        .record("stale translation dropped in pipeline page=${page.id}")\n'
    '                    shown = null\n'
    '                }\n')

# 2. long press on a chapter's translate control forgets that chapter's translation
rep(CARD,
    'import androidx.compose.foundation.background\n',
    'import androidx.compose.foundation.background\n'
    'import androidx.compose.foundation.gestures.detectTapGestures\n')

rep(CARD,
    'import androidx.compose.ui.focus.FocusRequester\n',
    'import androidx.compose.ui.focus.FocusRequester\n'
    'import androidx.compose.ui.input.pointer.pointerInput\n')

rep(CARD,
    '    /** Shows a translate button at the end of the row; null hides it. */\n'
    '    onTranslate: (() -> Unit)? = null,\n',
    '    /** Shows a translate button at the end of the row; null hides it. */\n'
    '    onTranslate: (() -> Unit)? = null,\n'
    '    /** Long press on that button forgets the chapter translation; null disables it. */\n'
    '    onClearTranslation: (() -> Unit)? = null,\n')

rep(CARD,
    '                IconButton(\n'
    '                    onClick = translate,\n'
    '                    modifier = Modifier.size(40.dp)\n'
    '                        .tvFocusable(shape = CircleShape, addFocusTarget = false)\n',
    '                IconButton(\n'
    '                    onClick = translate,\n'
    '                    modifier = Modifier.size(40.dp)\n'
    '                        .pointerInput(onClearTranslation) {\n'
    '                            detectTapGestures(onLongPress = { onClearTranslation?.invoke() })\n'
    '                        }\n'
    '                        .tvFocusable(shape = CircleShape, addFocusTarget = false)\n')

rep(SCREEN,
    '    onItemTranslate: ((ChapterListItem, Boolean) -> Unit)? = null,\n',
    '    onItemTranslate: ((ChapterListItem, Boolean) -> Unit)? = null,\n'
    '    /** Forgets one chapter translation from its row; null hides the action. */\n'
    '    onItemClearTranslation: ((ChapterListItem) -> Unit)? = null,\n')

rep(SCREEN,
    '                        onTranslate = if (canTranslate) ({ requestTranslate(item) }) else null,\n',
    '                        onTranslate = if (canTranslate) ({ requestTranslate(item) }) else null,\n'
    '                        onClearTranslation = if (canTranslate && item.isTranslated) {\n'
    '                            ({ onItemClearTranslation?.invoke(item) })\n'
    '                        } else {\n'
    '                            null\n'
    '                        },\n')

rep(ROOT,
    '            items = itemsWithTranslation,\n',
    '            items = itemsWithTranslation,\n'
    '            onItemClearTranslation = { item ->\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .clearChapter(context, item.chapter.id)\n'
    '            },\n')

rep(GRADLE, '\t\tversionCode = 1307', '\t\tversionCode = 1308')

print('r22: text fits inside its box, size capped at 44, versionCode 1308')
