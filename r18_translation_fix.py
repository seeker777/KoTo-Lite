#!/usr/bin/env python3
"""KoTo Lite r18: a chapter read translated counts as translated, and its row says so.

A page finished while reading now records the chapter's page list and keeps its translation, so a
chapter that was read with auto-translation is recognised as translated from the chapter list
alone. The row draws a filled badge when a chapter is translated, the way Kototoro marks it.
"""
import sys

CARD = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterItemCard.kt'
READER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderScreenRoot.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r18: ' + message)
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


# 1. the row shows a filled badge once a chapter is translated, not just the outline icon
rep(CARD,
    'import androidx.compose.foundation.layout.size\n',
    'import androidx.compose.foundation.background\n'
    'import androidx.compose.foundation.layout.Box\n'
    'import androidx.compose.foundation.layout.size\n')

rep(CARD,
    'import androidx.compose.ui.Modifier\n',
    'import androidx.compose.ui.Alignment\n'
    'import androidx.compose.ui.Modifier\n'
    'import androidx.compose.ui.draw.clip\n')

rep(CARD,
    '                    } else {\n'
    '                        Icon(\n'
    '                            painter = painterResource(R.drawable.ic_translate),\n'
    '                            contentDescription = stringResource(R.string.translate_chapter),\n'
    '                            tint = MaterialTheme.colorScheme.primary,\n'
    '                            modifier = Modifier.size(22.dp),\n'
    '                        )\n'
    '                    }\n',
    '                    } else if (item.isTranslated) {\n'
    '                        // A finished chapter wears a filled badge, the way Kototoro marks it: it is\n'
    '                        // translated and it reads without a network.\n'
    '                        Box(\n'
    '                            modifier = Modifier.size(28.dp)\n'
    '                                .clip(CircleShape)\n'
    '                                .background(MaterialTheme.colorScheme.primary),\n'
    '                            contentAlignment = Alignment.Center,\n'
    '                        ) {\n'
    '                            Icon(\n'
    '                                painter = painterResource(R.drawable.ic_translate),\n'
    '                                contentDescription = stringResource(R.string.translate_chapter),\n'
    '                                tint = MaterialTheme.colorScheme.onPrimary,\n'
    '                                modifier = Modifier.size(16.dp),\n'
    '                            )\n'
    '                        }\n'
    '                    } else {\n'
    '                        Icon(\n'
    '                            painter = painterResource(R.drawable.ic_translate),\n'
    '                            contentDescription = stringResource(R.string.translate_chapter),\n'
    '                            tint = MaterialTheme.colorScheme.primary,\n'
    '                            modifier = Modifier.size(22.dp),\n'
    '                        )\n'
    '                    }\n')

rep(CARD,
    '                    if (progress != null && !item.isTranslated) {\n',
    '                    if (progress != null && progress > 0f && !item.isTranslated) {\n')

# 2. the reader hands its page list to the translator, which records the chapter and checks it
rep(READER,
    '    org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.pages = content.pages\n',
    '    org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.pages = content.pages\n'
    '    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner.onReaderPages(content.pages)\n')

QUEUE = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'

rep(QUEUE,
    '            for (chapterId in ordered) {\n'
    '                if (org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.isDone(chapterId)) continue\n'
    '                val loaded = runCatching { translateChaptersLoader.loadSingleChapter(chapterId) }.getOrDefault(false)\n'
    '                if (!loaded) continue\n'
    '                val pages = translateChaptersLoader.getPages(chapterId)\n'
    '                if (pages.isEmpty()) continue\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .translateChapterPages(context, translatePageLoader, chapterId, pages)\n'
    '            }\n',
    '            for (chapterId in ordered) {\n'
    '                if (org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.isDone(chapterId)) continue\n'
    '                // One chapter that will not translate must never stop the ones after it.\n'
    '                try {\n'
    '                    val loaded = runCatching {\n'
    '                        translateChaptersLoader.loadSingleChapter(chapterId)\n'
    '                    }.getOrDefault(false)\n'
    '                    if (!loaded) continue\n'
    '                    val pages = runCatching { translateChaptersLoader.getPages(chapterId) }\n'
    '                        .getOrDefault(emptyList())\n'
    '                    if (pages.isEmpty()) continue\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                        .translateChapterPages(context, translatePageLoader, chapterId, pages)\n'
    '                } catch (e: kotlinx.coroutines.CancellationException) {\n'
    '                    throw e\n'
    '                } catch (e: Throwable) {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(\n'
    '                        "chapter skipped chapter=$chapterId: ${e.message ?: e::class.java.simpleName}",\n'
    '                    )\n'
    '                }\n'
    '            }\n')

# 3. opening the chapter list checks the chapters it shows against what is already translated
rep(ROOT,
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.prime(\n'
    '                context,\n'
    '                collapsedChapters.filterIsInstance<ChapterListItem>().map { it.chapter.id },\n'
    '            )\n',
    '            val chapterIds = collapsedChapters.filterIsInstance<ChapterListItem>()\n'
    '                .map { it.chapter.id }\n'
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus\n'
    '                .prime(context, chapterIds)\n'
    '            // A chapter whose pages are all translated already counts as translated, and one\n'
    '            // that is half done says so, without translating anything again.\n'
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus\n'
    '                .reconcile(context, chapterIds)\n')

# 4. versionCode 1303 (r17) -> 1304
rep(GRADLE, '\t\tversionCode = 1303', '\t\tversionCode = 1304')

print('r18: translated chapters recorded, reconciled and marked, versionCode 1304')
