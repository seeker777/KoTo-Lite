#!/usr/bin/env python3
"""KoTo Lite r19: a chapter that finished with a page it could not translate is settled, not busy.

A partial chapter is never picked up again on its own, its row shows the translated badge with a
marker instead of the spinner, and a tap translates only the pages that are missing.
"""
import sys

CARD = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterItemCard.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
SCREEN = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreen.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r19: ' + message)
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


# 1. the partial chapter wears the same badge with a marker, not a progress ring
rep(CARD,
    'import androidx.compose.foundation.background\n',
    'import androidx.compose.foundation.background\n'
    'import androidx.compose.foundation.border\n')

rep(CARD,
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
    '                        }\n',
    '                    } else if (item.isTranslated) {\n'
    '                        // A finished chapter wears a filled badge, the way Kototoro marks it: it is\n'
    '                        // translated and it reads without a network. A chapter that finished with a\n'
    '                        // page it could not translate keeps the same badge with a marker dot, so it\n'
    '                        // reads as done and never as busy.\n'
    '                        val partial = item.translationProgress != null\n'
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
    '                            if (partial) {\n'
    '                                Box(\n'
    '                                    modifier = Modifier\n'
    '                                        .align(Alignment.TopEnd)\n'
    '                                        .size(9.dp)\n'
    '                                        .clip(CircleShape)\n'
    '                                        .background(MaterialTheme.colorScheme.tertiary)\n'
    '                                        .border(\n'
    '                                            1.5.dp,\n'
    '                                            MaterialTheme.colorScheme.surface,\n'
    '                                            CircleShape,\n'
    '                                        ),\n'
    '                                )\n'
    '                            }\n'
    '                        }\n')

# 2. a partial chapter counts as translated for the row, and keeps its progress as the marker
rep(ROOT,
    '                        isTranslated = status.state == '
    'org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.State.DONE,\n'
    '                        translationProgress = status.progress,\n',
    '                        isTranslated = status.state != '
    'org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.State.RUNNING,\n'
    '                        translationProgress = if (\n'
    '                            status.state == '
    'org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.State.PARTIAL\n'
    '                        ) {\n'
    '                            status.progress\n'
    '                        } else {\n'
    '                            null\n'
    '                        },\n')

# 3. tapping a partial chapter retries the missing pages straight away, with no confirmation
rep(SCREEN,
    '        if (item.isTranslated || item.isTranslationStale) {\n',
    '        // A chapter that is only partly translated has nothing to lose: a tap retries the\n'
    '        // missing pages instead of asking whether to drop the existing ones.\n'
    '        if ((item.isTranslated && item.translationProgress == null) || item.isTranslationStale) {\n')

# 4. versionCode 1304 (r18) -> 1305
rep(GRADLE, '\t\tversionCode = 1304', '\t\tversionCode = 1305')

print('r19: partial chapters settle, badge marker, retry only missing pages, versionCode 1305')
