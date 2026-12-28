#!/usr/bin/env python3
"""KoTo Lite r16: the chapter-list translate switch works, and a chapter translation shows in the
status bar. The notifier itself lives in the sources r6 copies; this wires the switch."""
import sys

ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r16: ' + message)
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


# the "Show translate buttons" switch hides the row action and the selection action
rep(ROOT,
    '        onItemTranslate = { item, _ -> viewModel.translateChapters(listOf(item.chapter.id)) },\n',
    '        onItemTranslate = if (rowActions.showTranslate) {\n'
    '            { item, _ -> viewModel.translateChapters(listOf(item.chapter.id)) }\n'
    '        } else {\n'
    '            null\n'
    '        },\n')

rep(ROOT,
    '                canTranslate = true,\n',
    '                canTranslate = rowActions.showTranslate,\n')

# versionCode 1301 (r15) -> 1302
rep(GRADLE, '\t\tversionCode = 1301', '\t\tversionCode = 1302')

print('r16: translate switch wired, translation notification, versionCode 1302')
