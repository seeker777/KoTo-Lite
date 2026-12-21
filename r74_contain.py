#!/usr/bin/env python3
"""KoTo Lite r74: the text stays inside its container, and the container grows to hold it.

r73 made the Arabic as big as the space allowed and grew the OCR box outward with a scan
line. Two things were wrong with that. The scan could not stop at a thin outline when the
page margin was the same white as the bubble, so the text walked out onto the paper. And
the size was chosen to fill the space, when what Ahmed wants is the opposite: the size he
picked on the slider, with the container stretched a little to hold all of it.

The rule now:

1. The text never leaves the container. The container is measured from the page: a flood
   fill of the connected container colour, seeded from inside the block, with each side
   read as a band of pixels rather than one line so a 1-2px outline stops it. That is what
   keeps a white bubble on a white margin from running to the paper edge.

2. The size comes from the slider. textSizeFor() is r72's rule read against the box the
   block came with, so the look at 40 does not move.

3. The container grows to the text, by as little as it needs. The block first tries its own
   box at that size; only if the text does not fit does it step outward (fine stages) until
   it does. The ceiling is bubbleAllowance(): the measured container plus an 8% margin,
   never past the page edge and never into a neighbour.

4. The patch follows the container's shape. A round bubble stays round (the corners of the
   measured region are outside the fill, so they are not the container's colour), a square
   speech or narration box stays square (the fill reaches its corners). Nothing is turned
   from one into the other.

5. Only when the text cannot fit the allowance at the slider size does it get smaller, and
   then it is fitted into the allowance itself.

The 10.5px floor, the verified line-by-line fit and the inset past the outline stay.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r74: ' + message)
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


# --- 1. layoutBlock: the size from the slider, the container grown to hold it ----------
rep(RENDERER,
    '''        // r72: no min(scale, 1f) clamp. The old clamp is why the largest of the
        // three old choices could not reach past the normal one, and why a wider
        // font came out small. A high slider value keeps growing the box now.
        val comfortable = MIN_TEXT_SIZE * 1.45f * scale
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
        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE)''',
    '''        // r74: the size comes from the slider and the container grows to hold it. The size
        // is the one this block would get in the box it came with (r72's rule, so the look
        // at 40 does not move); the box then grows only as far as the text actually needs,
        // never to fill the container, and only up to the allowance measured around it.
        val (region, square) = bubbleRegion(source, box, fillColor, growthLimits(box, neighbours, pageWidth, pageHeight))
        val allowance = bubbleAllowance(region, box, neighbours, pageWidth, pageHeight)
        val size = textSizeFor(box, pad, scale)
        var best = fitInAt(text, box, pad, paint, size, fillColor, square)
        if (best == null) {
            for ((growW, growH) in GROWTH_STAGES) {
                val rect = grown(box, allowance, growW, growH)
                val fit = fitInAt(text, rect, pad, paint, size, fillColor, square) ?: continue
                best = fit
                break
            }
        }
        // The text never leaves the container. Only when it cannot fit the allowance at the
        // slider size does it get smaller, and then it is fitted into the allowance itself.
        val chosen = best
        if (chosen == null || !insideRegion(allowance, chosen)) {
            return fitIn(text, allowance, pad, paint, scale, fillColor, MIN_TEXT_SIZE, square)
                ?: fitIn(text, allowance, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE, square)
        }
        return chosen''')

# the box no longer needs a bubble limit of its own: layoutBlock measures the container
rep(RENDERER,
    '        val limits = growthLimits(box, neighbours, pageWidth, pageHeight)\n',
    '')

# --- 2. growth stages: small steps, because the container only grows as far as needed --
rep(RENDERER,
    '    private val GROWTH_STAGES = listOf(\n'
    '        0f to 0f, 0.14f to 0.22f, 0.28f to 0.45f, 0.45f to 0.7f,\n'
    '    )',
    '    // r74: small steps. The container grows only as far as the text needs, so a coarse\n'
    '    // ladder would overshoot it; bubbleAllowance() is the ceiling.\n'
    '    private val GROWTH_STAGES = listOf(\n'
    '        0f to 0f, 0.08f to 0.1f, 0.16f to 0.2f, 0.25f to 0.3f,\n'
    '        0.35f to 0.45f, 0.5f to 0.6f, 0.7f to 0.85f, 0.9f to 1.1f,\n'
    '    )')

# --- 3. layoutBlock needs the page ---------------------------------------
rep(RENDERER,
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor,''',
    '''            val item = layoutBlock(
                source, group.text, group.rect, pad, typeface, scale, fillColor,''')

rep(RENDERER,
    '''    private fun layoutBlock(
        text: String,
        box: RectF,''',
    '''    private fun layoutBlock(
        source: Bitmap,
        text: String,
        box: RectF,''')

# --- 4. the patch keeps the container's shape ----------------------------
rep(RENDERER,
    '''    private class Placed(
        val layout: StaticLayout,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val pad: Float,
        val size: Float,
        /** The original bubble colour sampled under this group; the patch is filled with it. */
        val fillColor: Int,
    )''',
    '''    private class Placed(
        val layout: StaticLayout,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val pad: Float,
        val size: Float,
        /** The original bubble colour sampled under this group; the patch is filled with it. */
        val fillColor: Int,
        /** True when the container is a square box, so the patch keeps square corners. */
        val square: Boolean,
    )''')

rep(RENDERER,
    '                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f',
    '                // r74: a square speech or narration box keeps square corners; only a round\n'
    '                // bubble gets the rounded patch, so the shape the artist drew is the shape\n'
    '                // that grows.\n'
    '                val radius = if (item.square) 0f else min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f')

rep(RENDERER,
    '''        fillColor: Int,
        floor: Float,
    ): Placed? {''',
    '''        fillColor: Int,
        floor: Float,
        square: Boolean = false,
    ): Placed? {''')

rep(RENDERER,
    '        return place(layouts[answer]!!, box, pad, candidates[answer], fillColor)',
    '        return place(layouts[answer]!!, box, pad, candidates[answer], fillColor, square)')

rep(RENDERER,
    '''    private fun place(layout: StaticLayout, box: RectF, pad: Float, size: Float, fillColor: Int): Placed = Placed(
        layout = layout,
        left = box.left,
        top = box.top,
        right = box.right,
        bottom = box.bottom,
        pad = pad,
        size = size,
        fillColor = fillColor,
    )''',
    '''    private fun place(
        layout: StaticLayout,
        box: RectF,
        pad: Float,
        size: Float,
        fillColor: Int,
        square: Boolean = false,
    ): Placed = Placed(
        layout = layout,
        left = box.left,
        top = box.top,
        right = box.right,
        bottom = box.bottom,
        pad = pad,
        size = size,
        fillColor = fillColor,
        square = square,
    )''')

# --- 5. the measurement itself: fill, banded edges, allowance, size ---------
rep(RENDERER,
    '    /**\n'
    '     * How far [box] may grow: the page, and never into a neighbour. A',
    '''    /**
     * True when [placed] sits inside the region measured for its container.
     */
    private fun insideRegion(region: RectF, placed: Placed): Boolean =
        placed.left >= region.left - 0.5f && placed.top >= region.top - 0.5f &&
            placed.right <= region.right + 0.5f && placed.bottom <= region.bottom + 0.5f

    /**
     * The size this block gets at the current slider setting: r72's rule, read against the
     * box the block came with, so the look at 40 does not move. The container grows around
     * this size instead of the size growing into the container.
     */
    private fun textSizeFor(box: RectF, pad: Float, scale: Float): Float {
        val innerHeight = box.height() - 2 * pad
        val sizeCap = max(MAX_TEXT_SIZE, box.width() * 0.22f) * scale
        return min(innerHeight * 0.8f * scale, sizeCap).coerceAtLeast(MIN_TEXT_SIZE)
    }

    /**
     * How far the container may be stretched to hold the text: the measured container plus a
     * small margin, never past the page edge and never into a neighbour. The measured region
     * is already inside the outline, so the margin is the "a little, the size of the text"
     * allowance and nothing here can reach the artwork around the container.
     */
    private fun bubbleAllowance(
        region: RectF,
        box: RectF,
        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
    ): RectF {
        val margin = max(4f, min(region.width(), region.height()) * 0.08f)
        val hard = growthLimits(box, neighbours, pageWidth, pageHeight)
        val edge = 4f
        val left = max(max(hard.left, edge), region.left - margin)
        val top = max(max(hard.top, edge), region.top - margin)
        val right = min(min(hard.right, pageWidth - edge), region.right + margin)
        val bottom = min(min(hard.bottom, pageHeight - edge), region.bottom + margin)
        return RectF(
            min(left, box.left), min(top, box.top),
            max(right, box.right), max(bottom, box.bottom),
        )
    }

    /** [text] at exactly [size] inside [box], or null when it does not fit. */
    private fun fitInAt(
        text: String,
        box: RectF,
        pad: Float,
        basePaint: TextPaint,
        size: Float,
        fillColor: Int,
        square: Boolean,
    ): Placed? {
        val innerWidth = box.width() - 2 * pad
        val innerHeight = box.height() - 2 * pad
        if (innerWidth < 8f || innerHeight < 8f) return null
        val layoutWidth = innerWidth.toInt().coerceAtLeast(1)
        val paint = TextPaint(basePaint).apply { textSize = size }
        val words = text.split(' ', '\\n', '\\t').filter { it.isNotEmpty() }
        if (words.any { paint.measureText(it) > innerWidth }) return null
        val layout = buildLayout(text, paint, layoutWidth)
        val fits = layout.height <= innerHeight + 0.5f &&
            (0 until layout.lineCount).all { line ->
                layout.getLineLeft(line) >= -1f && layout.getLineRight(line) <= layoutWidth + 1f
            }
        return if (fits) place(layout, box, pad, size, fillColor, square) else null
    }

    /**
     * The container this block sits in, measured from the page, and whether it is a square
     * box.
     *
     * The fill starts from the container-coloured cells inside the box (the lettering covers
     * the middle of it, so a single centre pixel would often find nothing) and spreads
     * through connected pixels of the sampled colour, bounded by the page, the neighbours and
     * half again the box. A scan line can step over a thin outline; a fill that starts inside
     * the container cannot reach the margin unless the outline really has a hole in it.
     *
     * Each side is then checked at one-pixel resolution with a band a couple of pixels deep.
     * If that band is still container colour the side keeps the box it was given: that is the
     * case that walked the text onto the page in r73, where the bubble and the margin are the
     * same white. The result is inset a little so glyph edges never touch the outline.
     *
     * The corners of the filled region say what shape the container is: a square box has its
     * corners inside the fill, a round bubble does not.
     */
    private fun bubbleRegion(source: Bitmap, box: RectF, fillColor: Int, limits: RectF): Pair<RectF, Boolean> {
        if (box.width() < 4f || box.height() < 4f) return RectF(box) to false
        val capLeft = max(limits.left, box.centerX() - box.width() * 0.75f)
        val capRight = min(limits.right, box.centerX() + box.width() * 0.75f)
        val capTop = max(limits.top, box.centerY() - box.height() * 0.75f)
        val capBottom = min(limits.bottom, box.centerY() + box.height() * 0.75f)
        if (capRight - capLeft < 4f || capBottom - capTop < 4f) return RectF(box) to false
        val region = PageRegion.of(source, capLeft, capTop, capRight, capBottom)
        if (region.width < 3 || region.height < 3) return RectF(box) to false

        val step = max(2, (min(box.width(), box.height()) * 0.05f).toInt())
        val cols = (region.width - 1) / step + 1
        val rows = (region.height - 1) / step + 1
        val seen = BooleanArray(cols * rows)
        val queue = IntArray(cols * rows)
        var head = 0
        var tail = 0
        for (row in 0 until rows) {
            for (col in 0 until cols) {
                val x = region.left + col * step
                val y = region.top + row * step
                if (x < box.left - step || x > box.right + step) continue
                if (y < box.top - step || y > box.bottom + step) continue
                if (!region.isBubble(fillColor, x, y)) continue
                val index = row * cols + col
                if (seen[index]) continue
                seen[index] = true
                queue[tail++] = index
            }
        }
        if (tail == 0) return RectF(box) to false
        var minCol = cols
        var maxCol = 0
        var minRow = rows
        var maxRow = 0
        while (head < tail) {
            val index = queue[head++]
            val col = index % cols
            val row = index / cols
            if (col < minCol) minCol = col
            if (col > maxCol) maxCol = col
            if (row < minRow) minRow = row
            if (row > maxRow) maxRow = row
            if (col > 0) {
                val next = index - 1
                if (!seen[next] &&
                    region.isBubble(fillColor, region.left + (col - 1) * step, region.top + row * step)
                ) {
                    seen[next] = true
                    queue[tail++] = next
                }
            }
            if (col + 1 < cols) {
                val next = index + 1
                if (!seen[next] &&
                    region.isBubble(fillColor, region.left + (col + 1) * step, region.top + row * step)
                ) {
                    seen[next] = true
                    queue[tail++] = next
                }
            }
            if (row > 0) {
                val next = index - cols
                if (!seen[next] &&
                    region.isBubble(fillColor, region.left + col * step, region.top + (row - 1) * step)
                ) {
                    seen[next] = true
                    queue[tail++] = next
                }
            }
            if (row + 1 < rows) {
                val next = index + cols
                if (!seen[next] &&
                    region.isBubble(fillColor, region.left + col * step, region.top + (row + 1) * step)
                ) {
                    seen[next] = true
                    queue[tail++] = next
                }
            }
        }

        // A square box has the fill in its corners; a round bubble cannot reach them.
        var cornerHits = 0
        if (seen[minRow * cols + minCol]) cornerHits++
        if (seen[minRow * cols + maxCol]) cornerHits++
        if (seen[maxRow * cols + minCol]) cornerHits++
        if (seen[maxRow * cols + maxCol]) cornerHits++
        val square = cornerHits >= 3

        val band = max(1, step / 2)
        val rowsFrom = (region.top + minRow * step).toFloat()
        val rowsTo = (region.top + maxRow * step).toFloat()
        val colsFrom = (region.left + minCol * step).toFloat()
        val colsTo = (region.left + maxCol * step).toFloat()
        val left = region.side(fillColor, region.left + minCol * step, box.left.toInt(), region.left,
            rowsFrom, rowsTo, band, vertical = true, outward = false)
        val right = region.side(fillColor, region.left + maxCol * step, box.right.toInt(), region.left + region.width - 1,
            rowsFrom, rowsTo, band, vertical = true, outward = true)
        val top = region.side(fillColor, region.top + minRow * step, box.top.toInt(), region.top,
            colsFrom, colsTo, band, vertical = false, outward = false)
        val bottom = region.side(fillColor, region.top + maxRow * step, box.bottom.toInt(), region.top + region.height - 1,
            colsFrom, colsTo, band, vertical = false, outward = true)
        // Stop short of the outline: a glyph edge on the line reads as a broken container.
        val inset = max(2f, step * 1.5f)
        return RectF(
            min(box.left, left + inset), min(box.top, top + inset),
            max(box.right, right - inset), max(box.bottom, bottom - inset),
        ) to square
    }

    /**
     * One side of the container, at one-pixel resolution. [measured] is what the fill found,
     * [boxEdge] is the box the block came with, [capEdge] is the outer limit. A side only
     * extends one band past the fill (the fill is coarse), and if the band just beyond it is
     * still container colour the fill has crossed a thin outline and this side keeps the box:
     * the original lettering always fits the box it was found in.
     */
    private fun PageRegion.side(
        fillColor: Int,
        measured: Int,
        boxEdge: Int,
        capEdge: Int,
        from: Float,
        to: Float,
        band: Int,
        vertical: Boolean,
        outward: Boolean,
    ): Float {
        var edge = measured
        val limit = if (outward) min(capEdge, measured + band * 2) else max(capEdge, measured - band * 2)
        while (if (outward) edge < limit else edge > limit) {
            val next = if (outward) edge + 1 else edge - 1
            if (!bandIsBubble(fillColor, next, from, to, band, vertical)) break
            edge = next
        }
        val beyond = if (outward) edge + 1 else edge - 1
        if (bandIsBubble(fillColor, beyond, from, to, band, vertical)) {
            // Still container colour beyond the measured edge: the fill crossed a thin
            // outline, so this side stays on the box rather than on the page.
            return boxEdge.toFloat()
        }
        return edge.toFloat()
    }

    /** True when most of a band of pixels straddling [position] is the container colour. */
    private fun PageRegion.bandIsBubble(
        fillColor: Int,
        position: Int,
        from: Float,
        to: Float,
        band: Int,
        vertical: Boolean,
    ): Boolean {
        var hits = 0
        var total = 0
        val samples = 9
        for (i in 0 until samples) {
            val t = from + (to - from) * i / (samples - 1).toFloat()
            for (offset in -band..band) {
                val p = position + offset
                val x = (if (vertical) p else t).toInt()
                val y = (if (vertical) t else p).toInt()
                total++
                if (isBubble(fillColor, x, y)) hits++
            }
        }
        return total > 0 && hits * 10 >= total * 7
    }

    /** The pixels around one block, read once: a per-sample getPixel is far too slow. */
    private class PageRegion(
        val data: IntArray,
        val left: Int,
        val top: Int,
        val width: Int,
        val height: Int,
    ) {
        fun isBubble(fillColor: Int, x: Int, y: Int): Boolean {
            val px = x - left
            val py = y - top
            if (px < 0 || py < 0 || px >= width || py >= height) return false
            val pixel = data[py * width + px]
            if (Color.alpha(pixel) < 128) return false
            val distance = kotlin.math.abs((pixel shr 16 and 0xFF) - (fillColor shr 16 and 0xFF)) +
                kotlin.math.abs((pixel shr 8 and 0xFF) - (fillColor shr 8 and 0xFF)) +
                kotlin.math.abs((pixel and 0xFF) - (fillColor and 0xFF))
            return distance <= 60
        }

        companion object {
            fun of(source: Bitmap, l: Float, t: Float, r: Float, b: Float): PageRegion {
                val left = l.toInt().coerceIn(0, source.width - 1)
                val top = t.toInt().coerceIn(0, source.height - 1)
                val right = r.toInt().coerceIn(left + 1, source.width)
                val bottom = b.toInt().coerceIn(top + 1, source.height)
                val width = right - left
                val height = bottom - top
                val data = IntArray(width * height)
                source.getPixels(data, 0, width, left, top, width, height)
                return PageRegion(data, left, top, width, height)
            }
        }
    }

    /**
     * How far [box] may grow: the page, and never into a neighbour. A''')

# --- 6. version ------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1360') != 1:
    die('expected versionCode 1360 from r72')
write(GRADLE, gradle.replace('\t\tversionCode = 1360', '\t\tversionCode = 1363'))

# --- post-conditions -------------------------------------------------------
text = read(RENDERER)
for token in ('bubbleAllowance(region, box, neighbours, pageWidth, pageHeight)',
              'val (region, square) = bubbleRegion(', 'insideRegion(allowance, chosen)',
              'fitInAt(text, box, pad, paint, size, fillColor, square)', 'PageRegion.of(source',
              'val square: Boolean,', 'if (item.square) 0f else'):
    if token not in text:
        die('missing ' + token)
for gone in ('val comfortable', 'edgeIsBubble(', 'box.width() * 2.2f'):
    if gone in text:
        die('still present: ' + gone)

print('r74: the container grows to the text (fill-measured region, banded edges, shape kept, containment)')
