#!/usr/bin/env python3
"""KoTo Lite r17: a chapter translation keeps running when the app is not in front.

The translation service, the foreground notification and the pending-chapter record live in the
sources r6 copies. This registers the service and resumes a chapter that was interrupted when the
chapter list is opened again.
"""
import sys

MANIFEST = 'app/src/main/AndroidManifest.xml'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r17: ' + message)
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


# 1. the translation service
rep(MANIFEST,
    '\t\t<service\n'
    '\t\t\tandroid:name="org.skepsun.kototoro.alternatives.ui.AutoFixService"\n',
    '\t\t<service\n'
    '\t\t\tandroid:name="org.skepsun.kototoro.reader.mangatranslate.TranslateService"\n'
    '\t\t\tandroid:exported="false"\n'
    '\t\t\tandroid:foregroundServiceType="dataSync"\n'
    '\t\t\tandroid:label="@string/translate_chapter" />\n'
    '\t\t<service\n'
    '\t\t\tandroid:name="org.skepsun.kototoro.alternatives.ui.AutoFixService"\n')

# 2. a chapter that was interrupted picks up where it stopped
rep(ROOT,
    '        LaunchedEffect(collapsedChapters.size) {\n'
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.prime(\n'
    '                context,\n'
    '                collapsedChapters.filterIsInstance<ChapterListItem>().map { it.chapter.id },\n'
    '            )\n'
    '        }\n',
    '        LaunchedEffect(collapsedChapters.size) {\n'
    '            org.skepsun.kototoro.reader.mangatranslate.ChapterTranslationStatus.prime(\n'
    '                context,\n'
    '                collapsedChapters.filterIsInstance<ChapterListItem>().map { it.chapter.id },\n'
    '            )\n'
    '            // A chapter whose translation was interrupted resumes from the pages still missing.\n'
    '            val pending = org.skepsun.kototoro.reader.mangatranslate.TranslateSettings\n'
    '                .pendingChapters(context)\n'
    '            if (pending.isNotEmpty()) {\n'
    '                val visible = collapsedChapters.filterIsInstance<ChapterListItem>()\n'
    '                    .map { it.chapter.id }\n'
    '                    .filter { it in pending }\n'
    '                if (visible.isNotEmpty()) viewModel.translateChapters(visible)\n'
    '            }\n'
    '        }\n')

# 3. versionCode 1302 (r16) -> 1303
rep(GRADLE, '\t\tversionCode = 1302', '\t\tversionCode = 1303')

print('r17: foreground translation service, resume on reopen, versionCode 1303')
