#!/usr/bin/env python3
"""KoTo Lite r20: a translate tap always answers back.

The ring is shown from the first moment of a run, even when every page is already stored, and the
list says in one line what happened: translated, translated with pages missing, or nothing left to do.
"""
import sys

CARD = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterItemCard.kt'
QUEUE = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r20: ' + message)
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


# 1. the ring shows as soon as a chapter starts, including at zero pages done
rep(CARD,
    '                    if (progress != null && progress > 0f && !item.isTranslated) {\n',
    '                    if (progress != null && !item.isTranslated) {\n')

# 1a. the running state keeps its progress, which is what draws the ring; only a finished chapter
# drops it, because the badge and the marker replace it
rep(ROOT,
    '                        translationProgress = if (\n'
    '                            status.state == '
    'org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.State.PARTIAL\n'
    '                        ) {\n',
    '                        translationProgress = if (\n'
    '                            status.state != '
    'org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.State.DONE\n'
    '                        ) {\n')

# 1b. one mark per row: the shared card stops drawing its own translated chip, because the row's
# translate control already carries the state and the two sat side by side
SHARED = 'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/core/ui/chapters/ChapterItemCard.kt'

rep(SHARED,
    '            if (item.isTranslated || item.isTranslationStale) {\n'
    '                // A filled chip, so the "translated" mark cannot be mistaken for the row\'s translate button.\n'
    '                Box(\n'
    '                    modifier = Modifier\n'
    '                        .padding(start = 8.dp)\n'
    '                        .size(20.dp)\n'
    '                        .clip(CircleShape)\n'
    '                        .background(\n'
    '                            if (item.isTranslationStale) {\n'
    '                                MaterialTheme.colorScheme.secondary.copy(alpha = 0.55f)\n'
    '                            } else {\n'
    '                                MaterialTheme.colorScheme.primary\n'
    '                            },\n'
    '                        ),\n'
    '                    contentAlignment = Alignment.Center,\n'
    '                ) {\n'
    '                    Icon(\n'
    '                        imageVector = ReaderPanelIcons.Translate,\n'
    '                        contentDescription = if (item.isTranslationStale) {\n'
    '                            "Translated with older settings"\n'
    '                        } else {\n'
    '                            "Translated"\n'
    '                        },\n'
    '                        tint = MaterialTheme.colorScheme.onPrimary,\n'
    '                        modifier = Modifier.size(13.dp),\n'
    '                    )\n'
    '                }\n'
    '            }\n',
    '            // The translated state is drawn once, by the row\'s own translate control: a second\n'
    '            // chip here put two marks side by side.\n')

# 2. one line at the end of a single chapter run, none while a selection runs through its queue
rep(QUEUE,
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                        .translateChapterPages(context, translatePageLoader, chapterId, pages)\n',
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                        .translateChapterPages(\n'
    '                            context,\n'
    '                            translatePageLoader,\n'
    '                            chapterId,\n'
    '                            pages,\n'
    '                            notify = ordered.size == 1,\n'
    '                        )\n')

# 3. versionCode 1305 (r19) -> 1306
rep(GRADLE, '\t\tversionCode = 1305', '\t\tversionCode = 1306')

print('r20: ring from the first frame, one line notice, nothing-to-do notice, versionCode 1306')
