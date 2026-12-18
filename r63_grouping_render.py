#!/usr/bin/env python3
"""KoTo Lite r63 part A: one bubble = one translation unit, and Arabic is
never drawn clipped.

Diagnosed from Ahmed's 2026-12-18 screenshots against the r62 tree.

1) A bubble split into a small first fragment + a big rest
   ("مجرد حقيقة ذلك" tiny above the rest of the same narration box,
   "سوف يراقب", "مثل كيف ذلك", ...). ML Kit sometimes hands back the
   first line of a bubble as its own block, and both safety nets that
   were supposed to rejoin it were far stricter than real manhwa
   typesetting:

   - MlKitOcrEngine.sameParagraph joined two blocks only when the gap
     between their TIGHT glyph boxes was <= 0.6 x the line height.
     Ordinary manhwa line spacing is a 0.5-1.0 x line-height gap
     between glyph boxes, so this was a coin flip, not a rule.
   - PageTranslationEngine.joins was effectively dead code: it demanded
     gap <= 0.18 x the SMALLER BLOCK's height (for a one-line fragment
     that is 0.18 of a line -- no real line spacing passes), centre
     drift < 0.25 x the NARROWER box (a short left-aligned first line
     fails), and it vetoed any join where the first part ended in .!?
     and the next started uppercase -- English manhwa lettering is ALL
     CAPS, so every multi-sentence bubble was vetoed.
   - Both groupers only ever compared a block with the LAST group, so a
     neighbouring bubble or SFX whose top fell between a bubble's two
     halves flushed the group and the halves could never rejoin.

   The small font was a symptom, not a separate bug: a one-line fragment
   gets a one-line-tall box, and Arabic line height (diacritics,
   1.12 spacing) only fits a small size in it.

   Fix: one shared BubbleGrouping rule used by both layers, driven by
   the geometry that actually separates the cases. ML Kit now carries
   each block's real line height and its own internal line gap (through
   TranslateBlock, rescaled across tile seams), so the page layer judges
   gaps in lines, not in whole blocks:
   - line heights more than 2x apart never join (SFX/display lettering
     vs dialogue);
   - gap <= 0.95 line: join with >25% horizontal overlap and plausible
     alignment (centres within 25% of the wider box, or a left/right
     edge within 8% -- centred and left-aligned narration both pass);
   - larger gaps only up to max(1.30 line, 1.6 x the block's OWN line
     spacing), capped at 1.6 lines, and then only with >=55% overlap
     and the same alignment. Separate bubbles keep the padding of two
     bubbles plus the space between them between their glyph boxes
     (typically 2.5+ lines), so they stay separate; a spacious
     narration box is allowed its own spacing and no more.
   - no sentence-punctuation veto (all caps), no text test at all:
     geometry is the guard.
   - every open group is a candidate and the closest one wins, so
     interleaved columns and SFX between halves no longer matter.
   Blocks with no line data (Lens, old cache) keep the old conservative
   page rule, because a multi-line block's height must never be mistaken
   for a line height.

2) Arabic clipped left/right inside a roomy bubble, and a small diamond
   bubble cut in half vertically. Two exact causes in TranslateRenderer:

   - THE clipping bug: the font-size binary search mutated ONE shared
     TextPaint (paint.textSize = candidates[index]) and built every
     probe StaticLayout on it. StaticLayout keeps the paint REFERENCE
     and draws with whatever size the paint holds at draw time, which
     after a binary search is the last PROBED candidate, not the chosen
     one -- usually the adjacent, ~6% LARGER, size that had just failed
     the fit test. Line breaks and centring were computed small, glyphs
     drawn big, so full-width lines overflowed both sides and clipRect
     cut them (exactly the oval and narration screenshots: roomy bubble,
     text cut at an invisible tight box). Intermittent, because
     sometimes the last probe happened to be the answer.
   - When nothing fit at MIN_TEXT_SIZE the renderer deliberately kept
     the smallest size and clipped to the box ("clipped inside the box
     as the second resort") -- the diamond bubble.

   Fix: every probe layout owns a copy of the paint; a size only counts
   as fitting when the built layout's height AND every line's physical
   left/right are inside the layout width (long words still veto a
   size, so Arabic is never broken letter by letter); clipRect is gone
   (the layout is verified, and a diacritic overhang should show, not
   be shaved). The OCR box is the tight GLYPH box, not the bubble --
   the screenshots show wide bubble whitespace around it -- so instead
   of insetting for an ellipse that is not in the data, a block that
   only fits tiny (or not at all) grows its box in stages (up to
   +45% wide / +70% tall), centred, clamped to the page and stopped
   before neighbouring blocks, and a grown box is only kept when the
   text actually gets >8% bigger. Below MIN_TEXT_SIZE down to 7px is
   the last resort, still only if it truly fits; if even that fails
   the original lettering is left, never clipped Arabic.

RENDER_VERSION 9 -> 10 so stored pages are redrawn without the clipping.
Grouping needs a re-read, so loose cached pages only regroup when the
translation layer is bumped / the chapter is translated again; archived
CBZs keep their text until retranslated, as before.

Not touched: translation text, dedupe, name protection, app version,
manga_build.sh.
"""
import sys

BASE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
FILES = {name: BASE + name for name in (
    'TranslateBlock.kt', 'MlKitOcrEngine.kt', 'PageTranslationEngine.kt',
    'TranslateRenderer.kt', 'TranslateCache.kt')}


def die(message):
    print('r63: ' + message)
    sys.exit(1)


s = {name: open(path, encoding='utf-8').read() for name, path in FILES.items()}

if 'object BubbleGrouping' in s['TranslateBlock.kt'] and \
        'private fun fitIn(' in s['TranslateRenderer.kt']:
    print('r63: grouping + rendering already applied, nothing to do')
    sys.exit(0)
if 'object BubbleGrouping' in s['TranslateBlock.kt'] or \
        'private fun fitIn(' in s['TranslateRenderer.kt']:
    die('half-applied tree, refusing to guess')


def rep(name, old, new, count=1):
    found = s[name].count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d'
            % (name, count, old[:70], found))
    s[name] = s[name].replace(old, new)


def swap(name, start, end, new, must_contain=(), must_not=()):
    """Replace [start, end) with new, checking the segment's shape first."""
    text = s[name]
    if text.count(start) != 1 or text.count(end) != 1:
        die('%s: segment anchors not unique (%d, %d)'
            % (name, text.count(start), text.count(end)))
    head, rest = text.split(start, 1)
    segment, tail = rest.split(end, 1)
    for fragment in must_contain:
        if fragment not in segment:
            die('%s: segment changed shape, missing %r' % (name, fragment))
    for fragment in must_not:
        if fragment in segment:
            die('%s: segment swallowed more than intended (%r)' % (name, fragment))
    s[name] = head + new + end + tail


# ============================================================ TranslateBlock
# Line geometry travels with the block (normalised to page height, 0 when
# unknown), and the one grouping rule both layers share lives beside it.
rep('TranslateBlock.kt', '''    val right: Float,
    val bottom: Float,
) {
''', '''    val right: Float,
    val bottom: Float,
    /** One OCR line's height, normalised to the page height; 0 when unknown. */
    val lineHeight: Float = 0f,
    /** The block's own gap between line boxes, same units; 0 for one line. */
    val lineGap: Float = 0f,
) {
''')

s['TranslateBlock.kt'] = s['TranslateBlock.kt'].rstrip('\n') + '''

\n/**
 * Whether two stacked text boxes are one bubble, judged in lines.
 *
 * A gap is only meaningful against the lettering that made it: manhwa line
 * spacing leaves 0.5-1.0 line heights between tight glyph boxes, while two
 * separate bubbles keep both bubbles' padding and the space between them in
 * that gap, typically two and a half lines or more. So a normal line gap
 * joins with modest overlap, a larger one only as far as the block's own
 * spacing explains it and only when the boxes really line up, and display
 * lettering never joins dialogue however close it sits. No text test: the
 * old "finished sentence, then a capital" veto fired on every all-caps
 * manhwa bubble that held two sentences.
 *
 * Coordinates may be pixels or page-normalised, as long as both boxes and
 * their line measurements share the space: vertical tests only ever compare
 * vertical quantities, horizontal tests only horizontal ones.
 */
object BubbleGrouping {

    class Box(
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val lineHeight: Float,
        val lineGap: Float,
    )

    fun sameBubble(above: Box, below: Box): Boolean {
        val gap = below.top - above.bottom
        val overlap = minOf(above.right, below.right) - maxOf(above.left, below.left)
        val narrower = minOf(above.right - above.left, below.right - below.left)
        val wider = maxOf(above.right - above.left, below.right - below.left)
        if (narrower <= 0f || wider <= 0f || overlap <= 0f) return false
        val overlapRatio = overlap / narrower
        // Centred dialogue lines up by centre, narration by an edge; a short
        // first line passes either way, a neighbouring column passes neither.
        val centreDrift = kotlin.math.abs(
            (above.left + above.right) / 2f - (below.left + below.right) / 2f,
        )
        val aligned = centreDrift <= wider * 0.25f ||
            kotlin.math.abs(above.left - below.left) <= wider * 0.08f ||
            kotlin.math.abs(above.right - below.right) <= wider * 0.08f
        if (above.lineHeight <= 0f || below.lineHeight <= 0f) {
            // No line data (Lens, an old cache): a whole block's height must
            // never be read as a line height, so keep the old tight rule.
            val height = minOf(above.bottom - above.top, below.bottom - below.top)
            return height > 0f && gap >= -height * 0.5f && gap <= height * 0.18f &&
                overlapRatio > 0.6f && aligned
        }
        val line = minOf(above.lineHeight, below.lineHeight)
        // Shouted display lettering beside ordinary dialogue is its own thing.
        if (maxOf(above.lineHeight, below.lineHeight) > line * 2f) return false
        if (gap < -line * 0.5f) return false
        if (gap <= line * 0.95f) return overlapRatio > 0.25f && aligned
        // Past a normal line gap, only this lettering's own spacing can
        // explain the distance, and the boxes must genuinely line up.
        val known = maxOf(above.lineGap, below.lineGap)
        val allowed = minOf(line * 1.6f, maxOf(line * 1.3f, known * 1.6f))
        return gap <= allowed && overlapRatio >= 0.55f && aligned
    }

    /**
     * Groups [items], already in reading order, into bubbles. Every open
     * group is a candidate and the closest one wins: comparing only with the
     * last group meant a neighbouring bubble or a sound effect whose top
     * fell between one bubble's two halves kept those halves apart forever.
     */
    fun <T> group(items: List<T>, boxOf: (T) -> Box): List<List<T>> {
        val groups = ArrayList<MutableList<T>>()
        for (item in items) {
            val box = boxOf(item)
            var best: MutableList<T>? = null
            var bestGap = Float.MAX_VALUE
            for (candidate in groups) {
                val last = boxOf(candidate.last())
                if (!sameBubble(last, box)) continue
                val gap = box.top - last.bottom
                if (gap < bestGap) {
                    bestGap = gap
                    best = candidate
                }
            }
            if (best != null) best.add(item) else groups.add(mutableListOf(item))
        }
        return groups
    }
}
'''

# ============================================================= MlKitOcrEngine
rep('MlKitOcrEngine.kt', '''                        lineHeight = lines.maxOf { it.box.bottom - it.box.top }
                            .toFloat().coerceAtLeast(1f),
''', '''                        lineHeight = lines.maxOf { it.box.bottom - it.box.top }
                            .toFloat().coerceAtLeast(1f),
                        lineGap = lineGapOf(lines),
''')

swap('MlKitOcrEngine.kt',
     '            val paragraphs = ArrayList<MutableList<Area>>()\n',
     '            val blocks = paragraphs.mapNotNull { paragraph ->\n',
     '''            // ML Kit often hands back a bubble's first line as its own
            // block; BubbleGrouping rejoins it on line geometry, with every
            // open group a candidate, not just the one before it.
            val paragraphs = BubbleGrouping.group(areas) { area ->
                BubbleGrouping.Box(
                    area.left, area.top, area.right, area.bottom,
                    area.lineHeight, area.lineGap,
                )
            }

''',
     must_contain=('sameParagraph(previous, area)', 'paragraphs.add(current)'),
     must_not=('TranslateBlock(',))

rep('MlKitOcrEngine.kt', '''                    bottom = (bottom / height).coerceIn(0f, 1f),
                )
''', '''                    bottom = (bottom / height).coerceIn(0f, 1f),
                    // The lettering's own measurements travel with the block,
                    // so the page layer can judge a tile seam in lines too.
                    lineHeight = paragraph.minOf { it.lineHeight } / height,
                    lineGap = paragraph.maxOf { it.lineGap } / height,
                )
''')

swap('MlKitOcrEngine.kt',
     '    /**\n     * Two blocks belong to the same bubble when one sits right under the other, they overlap, and\n',
     '    private data class Area(\n',
     '''    /** The block's own mean gap between line boxes; 0 for a single line. */
    private fun lineGapOf(lines: List<RawLine>): Float {
        if (lines.size <= 1) return 0f
        val ordered = lines.sortedBy { it.box.top }
        var total = 0f
        var count = 0
        for (i in 1 until ordered.size) {
            val gap = (ordered[i].box.top - ordered[i - 1].box.bottom).toFloat()
            if (gap > 0f) {
                total += gap
                count++
            }
        }
        return if (count == 0) 0f else total / count
    }

''',
     must_contain=('private fun sameParagraph(', 'gap > lineHeight * 0.6f'))

rep('MlKitOcrEngine.kt', '''        val lineHeight: Float,
    )
''', '''        val lineHeight: Float,
        val lineGap: Float,
    )
''')

# The class doc still describes the old 0.6-line rule.
rep('MlKitOcrEngine.kt', ''' * One ML Kit text block is one bubble: its lines are joined into a single string, so a narration box
 * whose lines are spaced far apart is translated as one sentence and drawn in one box. Only blocks
 * that sit tightly one under the other are joined further, which covers a bubble ML Kit itself split
 * in two without ever joining two separate bubbles.
''', ''' * One ML Kit text block is usually one bubble: its lines are joined into a single string, so a
 * narration box whose lines are spaced far apart is translated as one sentence and drawn in one
 * box. A bubble ML Kit itself split -- most often its first line handed back alone -- is rejoined
 * by [BubbleGrouping], which judges the gap in lines against the lettering's own spacing.
''')

# ======================================================== PageTranslationEngine
swap('PageTranslationEngine.kt',
     '    /**\n     * Joins the halves of a bubble a tile seam cut in two:',
     '    /**\n     * Fills the bubbles through the keyless translator.',
     '''    /**
     * Joins the halves of a bubble a tile seam cut in two, and anything the
     * tile layer could not see whole. The same [BubbleGrouping] rule as the
     * OCR layer, on the line measurements the blocks now carry: the old rule
     * here demanded a gap under 0.18 of the smaller BLOCK -- under a fifth
     * of a line for a one-line fragment -- and vetoed a finished sentence
     * followed by a capital, which in all-caps lettering is every bubble
     * holding two sentences, so in practice it never joined anything.
     */
    fun groupBubbles(blocks: List<TranslateBlock>): List<TranslateBlock> {
        if (blocks.size <= 1) return blocks
        val ordered = blocks.sortedWith(compareBy({ it.top }, { it.left }))
        val groups = BubbleGrouping.group(ordered) { block ->
            BubbleGrouping.Box(
                block.left, block.top, block.right, block.bottom,
                block.lineHeight, block.lineGap,
            )
        }
        return groups.map { group ->
            if (group.size == 1) {
                group[0]
            } else {
                TranslateBlock(
                    original = group.joinToString(" ") { it.original }.replace(Regex("\\\\s+"), " ").trim(),
                    translated = "",
                    left = group.minOf { it.left },
                    top = group.minOf { it.top },
                    right = group.maxOf { it.right },
                    bottom = group.maxOf { it.bottom },
                    lineHeight = group.map { it.lineHeight }.filter { it > 0f }.minOrNull() ?: 0f,
                    lineGap = group.maxOf { it.lineGap },
                )
            }
        }
    }

''',
     must_contain=('private fun joins(', 'gap > height * 0.18f',
                   'isUpperCase() == true'),
     must_not=('translateBlocks',))

rep('PageTranslationEngine.kt', '''                top = (tile.y0 + block.top * span) / height,
                bottom = (tile.y0 + block.bottom * span) / height,
''', '''                top = (tile.y0 + block.top * span) / height,
                bottom = (tile.y0 + block.bottom * span) / height,
                // Line measurements were normalised to the tile, not the page.
                lineHeight = block.lineHeight * span / height,
                lineGap = block.lineGap * span / height,
''')

# ============================================================ TranslateRenderer
rep('TranslateRenderer.kt', ''' * translation. Text is never squeezed below [MIN_TEXT_SIZE], never broken inside a word, and a block
 * that cannot be laid out legibly is left as the original rather than drawn as dots.
''', ''' * translation. Text is never broken inside a word and never drawn clipped: a layout only counts
 * when every line of it is verified inside its box, a tight box grows into the bubble's own
 * whitespace before the text shrinks below [MIN_TEXT_SIZE], and a block that still cannot be laid
 * out is left as the original rather than drawn cut in half.
''')

rep('TranslateRenderer.kt',
    '            val pad = max(3f, min(group.rect.width(), group.rect.height()) * 0.05f)\n',
    '            val pad = max(4f, min(group.rect.width(), group.rect.height()) * 0.06f)\n')

rep('TranslateRenderer.kt', '''            val item = layoutBlock(group.text, group.rect, pad, typeface, scale, fillColor) ?: continue
''', '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor,
                groups.filter { it !== group }.map { it.rect },
                output.width, output.height,
            ) ?: continue
''')

rep('TranslateRenderer.kt', '''            canvas.save()
            // The text stays inside its box, always.
            canvas.clipRect(item.left, item.top, item.right, item.bottom)
            canvas.translate(item.left + item.pad, offsetY)
''', '''            canvas.save()
            // No clip: the layout was verified line by line to fit this box,
            // and a clip only ever shaved diacritics -- or, when the size
            // search and the drawing disagreed, whole letters.
            canvas.translate(item.left + item.pad, offsetY)
''')

swap('TranslateRenderer.kt',
     '    /**\n     * Fits [text] inside [box] at the largest readable size:',
     '    private fun place(',
     '''    /**
     * Fits [text] at the largest readable size, and never clipped.
     *
     * [box] is the OCR glyph box, not the bubble: the bubble keeps wide
     * whitespace around it, so a block that only fits tiny, or not at all,
     * grows its box into that whitespace in stages -- centred, clamped to
     * the page, stopped before its neighbours -- and a grown box is kept
     * only when the text really gets bigger. Shrinking below
     * [MIN_TEXT_SIZE] is the last resort, and even that must truly fit;
     * otherwise the original lettering stays. The old second resort was to
     * keep the smallest size and clip it to the box, which is how a small
     * diamond bubble came out cut in half.
     */
    private fun layoutBlock(
        text: String,
        box: RectF,
        pad: Float,
        typeface: Typeface,
        scale: Float,
        fillColor: Int,
        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
    ): Placed? {
        if (text.isBlank() || box.width() < 8f || box.height() < 8f) return null
        val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
            // White Arabic on a dark bubble, black on a light one.
            color = textColorFor(fillColor)
            // A font that carries Arabic: the platform sans-serif family, shaped by the platform.
            this.typeface = typeface
            isSubpixelText = true
        }
        val limits = growthLimits(box, neighbours, pageWidth, pageHeight)
        // Comfortable is comfortably above the minimum; a user who asked for
        // small text is not grown past their own setting to reach it.
        val comfortable = MIN_TEXT_SIZE * 1.45f * min(scale, 1f)
        var best: Placed? = null
        var largest = box
        for ((growW, growH) in GROWTH_STAGES) {
            val rect = grown(box, limits, growW, growH)
            largest = rect
            val fit = fitIn(text, rect, pad, paint, scale, fillColor, MIN_TEXT_SIZE) ?: continue
            val current = best
            if (current == null || fit.size > current.size * 1.08f) best = fit
            if ((best?.size ?: 0f) >= comfortable) return best
        }
        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE)
    }

    /**
     * The largest size at or above [floor] whose built layout is verified
     * inside [box]: height, and every line's physical left and right. A word
     * wider than the box vetoes a size, because breaking Arabic inside a
     * word is what turns it into dots.
     */
    private fun fitIn(
        text: String,
        box: RectF,
        pad: Float,
        basePaint: TextPaint,
        scale: Float,
        fillColor: Int,
        floor: Float,
    ): Placed? {
        val innerWidth = box.width() - 2 * pad
        val innerHeight = box.height() - 2 * pad
        if (innerWidth < 8f || innerHeight < 8f) return null
        val layoutWidth = innerWidth.toInt().coerceAtLeast(1)
        // The same sizes the old shrink loop tried, largest first; binary search over them
        // instead of walking down one layout at a time.
        val candidates = ArrayList<Float>()
        // Display lettering fills its box: the old absolute 44px cap left Arabic
        // tiny inside a huge title block. The cap now scales with the box; the
        // fit check below still shrinks until the layout truly fits.
        val sizeCap = max(MAX_TEXT_SIZE, box.width() * 0.22f)
        var candidate = min(innerHeight * 0.8f * scale, sizeCap).coerceAtLeast(floor)
        while (candidate > floor) {
            candidates += candidate
            candidate -= max(1f, candidate * 0.06f)
        }
        candidates += floor
        val words = text.split(' ', '\\n', '\\t').filter { it.isNotEmpty() }
        val layouts = arrayOfNulls<StaticLayout>(candidates.size)
        val probed = BooleanArray(candidates.size)
        val fits = BooleanArray(candidates.size)
        fun probe(index: Int): Boolean {
            if (probed[index]) return fits[index]
            probed[index] = true
            // Every layout owns its paint. StaticLayout keeps the REFERENCE it
            // was built with and draws at whatever size that paint holds later,
            // so probing sizes on one shared paint drew the chosen layout at
            // the last probed size -- usually the larger one that had just
            // failed -- and full-width Arabic lines overflowed both sides of
            // a roomy bubble and were cut at the tight OCR box.
            val paint = TextPaint(basePaint).apply { textSize = candidates[index] }
            if (words.any { paint.measureText(it) > innerWidth }) return false
            val layout = buildLayout(text, paint, layoutWidth)
            layouts[index] = layout
            fits[index] = layout.height <= innerHeight + 0.5f &&
                (0 until layout.lineCount).all { line ->
                    layout.getLineLeft(line) >= -1f &&
                        layout.getLineRight(line) <= layoutWidth + 1f
                }
            return fits[index]
        }
        var low = 0
        var high = candidates.lastIndex
        var answer = -1
        while (low <= high) {
            val mid = (low + high) / 2
            if (probe(mid)) {
                answer = mid
                high = mid - 1
            } else {
                low = mid + 1
            }
        }
        if (answer < 0) return null
        return place(layouts[answer]!!, box, pad, candidates[answer], fillColor)
    }

    /**
     * How far [box] may grow: the page, and never into a neighbour. A
     * neighbour only fences the side it sits on, at the middle of the space
     * between them -- the neighbour may be growing too -- and only when it
     * is really in the way, not merely somewhere on the page.
     */
    private fun growthLimits(
        box: RectF,
        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
    ): RectF {
        var left = 0f
        var top = 0f
        var right = pageWidth.toFloat()
        var bottom = pageHeight.toFloat()
        for (other in neighbours) {
            val vertical = min(box.bottom, other.bottom) - max(box.top, other.top)
            val horizontal = min(box.right, other.right) - max(box.left, other.left)
            if (vertical > -box.height() * 0.45f) {
                if (other.right <= box.left) left = max(left, (other.right + box.left) / 2f)
                if (other.left >= box.right) right = min(right, (other.left + box.right) / 2f)
            }
            if (horizontal > -box.width() * 0.3f) {
                if (other.bottom <= box.top) top = max(top, (other.bottom + box.top) / 2f)
                if (other.top >= box.bottom) bottom = min(bottom, (other.top + box.bottom) / 2f)
            }
        }
        // The box itself is always inside its own limits, however close a
        // neighbour sits.
        return RectF(
            min(left, box.left), min(top, box.top),
            max(right, box.right), max(bottom, box.bottom),
        )
    }

    /** [box] grown by the given fractions, centred, shifted back inside [limits]. */
    private fun grown(box: RectF, limits: RectF, growW: Float, growH: Float): RectF {
        if (growW <= 0f && growH <= 0f) return RectF(box)
        val width = min(box.width() * (1f + growW), limits.width())
        val height = min(box.height() * (1f + growH), limits.height())
        val left = (box.centerX() - width / 2f)
            .coerceIn(limits.left, max(limits.left, limits.right - width))
        val top = (box.centerY() - height / 2f)
            .coerceIn(limits.top, max(limits.top, limits.bottom - height))
        return RectF(left, top, left + width, top + height)
    }

''',
     must_contain=('paint.textSize = candidates[index]',
                   'clipped to the box rather than shrinking on',
                   'val sizeCap = max(MAX_TEXT_SIZE, boxWidth * 0.22f)'),
     must_not=('sampleBubbleColor',))

rep('TranslateRenderer.kt', '''    private const val MIN_TEXT_SIZE = 12f
    private const val MAX_TEXT_SIZE = 44f
''', '''    private const val MIN_TEXT_SIZE = 12f

    /** Below the minimum, in the largest box the neighbours allow, before giving up. */
    private const val HARD_MIN_TEXT_SIZE = 7f
    private const val MAX_TEXT_SIZE = 44f

    /** Box growth, width and height fractions: the bubble's whitespace, in stages. */
    private val GROWTH_STAGES = listOf(
        0f to 0f, 0.14f to 0.22f, 0.28f to 0.45f, 0.45f to 0.7f,
    )
''')

# =============================================================== TranslateCache
rep('TranslateCache.kt', '        const val RENDER_VERSION = 9\n',
    '        const val RENDER_VERSION = 10\n')

# ============================================================ post-conditions
checks = {
    'TranslateBlock.kt': ('object BubbleGrouping', 'fun sameBubble(',
                          'val lineHeight: Float = 0f', 'gap <= line * 0.95f',
                          'line * 1.6f', 'overlapRatio >= 0.55f'),
    'MlKitOcrEngine.kt': ('BubbleGrouping.group(areas)', 'lineGapOf(lines)',
                          'paragraph.minOf { it.lineHeight } / height',
                          # r62 behaviour that must survive untouched
                          'refineLines(recognizer, bitmap, language, blockLines.flatten())',
                          'TranslateTextCleanup.needsOcrRetry(first)',
                          'PriorityGate(OCR_CONCURRENCY)'),
    'PageTranslationEngine.kt': ('BubbleGrouping.group(ordered)',
                                 'block.lineHeight * span / height',
                                 'fun dedupe(blocks: List<TranslateBlock>)',
                                 'TILE_OVERLAP = 0.04f'),
    'TranslateRenderer.kt': ('private fun fitIn(', 'TextPaint(basePaint)',
                             'layout.getLineRight(line) <= layoutWidth + 1f',
                             'HARD_MIN_TEXT_SIZE = 7f', 'GROWTH_STAGES',
                             'sampleBubbleColor(source, group.rect)',
                             'TextDirectionHeuristics.RTL'),
    'TranslateCache.kt': ('RENDER_VERSION = 10',),
}
for name, fragments in checks.items():
    for fragment in fragments:
        assert fragment in s[name], 'r63 post-condition missing in %s: %s' % (name, fragment)
assert 'sameParagraph' not in s['MlKitOcrEngine.kt'], 'old 0.6-line rule survived'
assert 'height * 0.18f' not in s['PageTranslationEngine.kt'], 'old dead page rule survived'
assert 'clipRect' not in s['TranslateRenderer.kt'], 'clipping survived'
assert 'paint.textSize = candidates' not in s['TranslateRenderer.kt'], \
    'shared-paint size mutation survived'
for name, text in s.items():
    for opening, closing in (('{', '}'), ('(', ')'), ('[', ']')):
        if text.count(opening) != text.count(closing):
            die('%s: unbalanced %s%s (%d, %d)' % (name, opening, closing,
                text.count(opening), text.count(closing)))

for name, path in FILES.items():
    open(path, 'w', encoding='utf-8').write(s[name])
print('r63: bubbles grouped in lines (first line rejoined, separate bubbles '
      'kept apart), Arabic verified inside its box and never clipped')
