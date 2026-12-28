#!/usr/bin/env python3
"""KoTo Lite r32: one bubble is one box.

The OCR step used to throw away ML Kit's own text blocks and re-group the bare lines with a gap
rule strict enough to split a narration box with wide leading into one block per line, which then
reached both engines as separate bubbles. One ML Kit block is now one bubble, blocks are only
joined when they sit tightly one under the other, and the tile seam halves are joined after the
tiles are mapped back to the page, so both engines get the same bubbles.
"""
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
OCR = PKG + '/MlKitOcrEngine.kt'
ENGINE = PKG + '/PageTranslationEngine.kt'
AI = PKG + '/AiTranslator.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r32: ' + message)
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


# 1. the grouping arrived with the copied package
need(OCR, 'for (block in result.textBlocks) {')
need(OCR, 'val lineHeight = min(previous.lineHeight, next.lineHeight).coerceAtLeast(1f)')
need(OCR, 'ocr lines=$lineCount blocks=${blocks.size}')
need(ENGINE, 'fun groupBubbles(blocks: List<TranslateBlock>)')
need(ENGINE, 'private fun joins(previous: TranslateBlock, next: TranslateBlock)')
need(AI, 'Each numbered line is one')

# 2. versionCode 1317 (r31) -> 1318
rep(GRADLE, '\t\tversionCode = 1317', '\t\tversionCode = 1318')

print('r32: one bubble is one box, versionCode 1318')
