#!/usr/bin/env python3
"""KoTo Lite r31: one bubble is drawn once, on both engines.

A bubble that straddles a tiling seam is read twice, once per tile. The fast engine merged the two
reads after translating them; the AI engine merged nothing, so both copies reached the renderer,
which joins overlapping boxes into one line and printed the same words twice. The duplicate is now
dropped on the recognised text before either engine runs, the model is asked about each line once,
and the renderer refuses to print a line that is already in its box.
"""
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
ENGINE = PKG + '/PageTranslationEngine.kt'
RUNNER = PKG + '/TranslateRunner.kt'
AI = PKG + '/AiTranslator.kt'
RENDERER = PKG + '/TranslateRenderer.kt'
CACHE = PKG + '/TranslateCache.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r31: ' + message)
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


# 1. the fix itself arrived with the copied package
need(ENGINE, 'fun dedupe(blocks: List<TranslateBlock>)')
need(ENGINE, 'private fun comparable(text: String): String')
need(RUNNER, 'val blocks = engine.dedupe(rawBlocks)')
need(AI, 'val unique = LinkedHashSet(texts).toList()')
need(RENDERER, 'private fun comparable(text: String): String')
need(CACHE, 'const val RENDER_VERSION = 5')

# 2. versionCode 1316 (r30) -> 1317
rep(GRADLE, '\t\tversionCode = 1316', '\t\tversionCode = 1317')

print('r31: one bubble drawn once on both engines, versionCode 1317')
