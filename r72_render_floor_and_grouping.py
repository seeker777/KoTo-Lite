#!/usr/bin/env python3
"""KoTo Lite r72: no line drawn below the legible floor, and a bubble's lines merged
even when the OCR sends no line measurements.

Ahmed's 2026-12-20 report, four screenshots: inside a single bubble one line came out
as an illegible band a few pixels tall, and some bubbles stayed Korean. Reading the
code that actually ships (the chain rewrites these files at build time, so the repo's
base copies are not what runs):

1. The band. The renderer already never clips and already grows a box into the
   whitespace, so the band is not a cut line: it is a line drawn at the hard floor,
   HARD_MIN_TEXT_SIZE = 7f, when nothing larger fits the box the block got. That
   happens when a bubble's lines reach the renderer as separate blocks, each with a
   one-line box while its Arabic needs two. The grouping rule is line-aware, but its
   no-line-data branch is the old tight one (gap <= 0.18 of the block height), so any
   block without line measurements stays its own block. Raise the floor to 10.5f: below
   that Arabic is unreadable anyway, and a block that cannot reach it is dropped and
   leaves the original lettering whole, which is what the renderer already does when
   nothing fits.

2. Grouping without line data: allow a gap up to 0.55 of the smaller box height with
   overlap above half and the same alignment test, instead of 0.18. Blocks that carry
   line heights are untouched, because they never reach that branch. A 2.6-line cap
   stops the looser rule from swallowing a second bubble stacked close above.

3. The page trail now records the smallest size drawn and how many groups were
   dropped, so the next report from the device says which path a page took instead of
   being inferred from a screenshot.

The hybrid fallback for a blank AI answer already exists (TranslateRunner keeps the
fast translation per block), so nothing here touches it.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
BLOCK = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateBlock.kt'
RUNNER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRunner.kt'


def die(message):
    print('r72: ' + message)
    sys.exit(1)


def read(path):
    return (root / path).read_text(encoding='utf-8')


def write(path, text):
    (root / path).write_text(text, encoding='utf-8')


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    write(path, text.replace(old, new))


# --- 1. the legible floor, and the numbers the trail needs -------------------
rep(RENDERER, '    private const val HARD_MIN_TEXT_SIZE = 7f',
    '    private const val HARD_MIN_TEXT_SIZE = 10.5f')

rep(RENDERER,
    '        val lastTextSize: Float,\n    )',
    '        val lastTextSize: Float,\n'
    '        /** The smallest size actually drawn on this page, 0 when nothing was. */\n'
    '        val smallestTextSize: Float,\n    )')

rep(RENDERER,
    '        var lastSize = 0f\n',
    '        var lastSize = 0f\n'
    '        var smallestSize = 0f\n')

rep(RENDERER,
    '            lastSize = item.size\n',
    '            lastSize = item.size\n'
    '            if (smallestSize == 0f || item.size < smallestSize) smallestSize = item.size\n')

rep(RENDERER,
    '            lastTextSize = lastSize,\n        )',
    '            lastTextSize = lastSize,\n'
    '            smallestTextSize = smallestSize,\n        )')

# --- 2. grouping without line measurements ----------------------------------
rep(BLOCK,
    '            return height > 0f && gap >= -height * 0.5f && gap <= height * 0.18f &&\n'
    '                overlapRatio > 0.6f && aligned',
    '            // r72: without line measurements the old rule allowed only a fifth of the\n'
    '            // box height, so a bubble whose lines arrived as separate boxes stayed\n'
    '            // separate and each line got its own one-line box for a two-line Arabic\n'
    '            // sentence. Allow a normal line gap, still demanding that the boxes overlap\n'
    '            // by half and line up.\n'
    '            return height > 0f && gap >= -height * 0.5f && gap <= height * 0.55f &&\n'
    '                overlapRatio > 0.5f && aligned')

rep(BLOCK,
    '            for (candidate in groups) {\n'
    '                val last = boxOf(candidate.last())\n'
    '                if (!sameBubble(last, box)) continue\n',
    '            for (candidate in groups) {\n'
    '                val last = boxOf(candidate.last())\n'
    '                if (!sameBubble(last, box)) continue\n'
    '                // A bubble is at most 2.6 lines tall: past that this is a second\n'
    '                // bubble stacked close above, not another line of this one.\n'
    '                val line = minOf(last.lineHeight, box.lineHeight)\n'
    '                if (line > 0f && box.bottom - boxOf(candidate.first()).top > line * 2.6f) continue\n')

# --- 3. the page trail ------------------------------------------------------
rep(RUNNER,
    '            "render page=$pageId $tag ${report.pageWidth}x${report.pageHeight} " +\n'
    '                "drawn=${report.drawn}/${report.total} size=${report.lastTextSize.roundToInt()} " +\n',
    '            "render page=$pageId $tag ${report.pageWidth}x${report.pageHeight} " +\n'
    '                "drawn=${report.drawn}/${report.total} size=${report.lastTextSize.roundToInt()} " +\n'
    '                "min=${report.smallestTextSize.roundToInt()} dropped=${report.total - report.drawn} " +\n')

# --- version ---------------------------------------------------------------
GRADLE = 'app/build.gradle'
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1358') != 1:
    die('expected versionCode 1358 from r71')
write(GRADLE, gradle.replace('\t\tversionCode = 1358', '\t\tversionCode = 1359'))

# --- post-conditions --------------------------------------------------------
text = read(RENDERER)
if 'HARD_MIN_TEXT_SIZE = 10.5f' not in text:
    die('renderer floor not applied')
if 'smallestTextSize = smallestSize' not in text:
    die('renderer report not extended')
text = read(BLOCK)
if 'height * 0.55f' not in text:
    die('grouping gap not applied')
if 'line * 2.6f' not in text:
    die('grouping cap not applied')
if 'min=${report.smallestTextSize.roundToInt()}' not in read(RUNNER):
    die('trail not extended')

print('r72: legible floor 10.5, grouping gap 0.55 without line data, 2.6-line cap, page trail')
