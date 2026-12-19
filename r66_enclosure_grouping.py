#!/usr/bin/env python3
"""KoTo Lite r66 core: a bubble or a box is one block, in every language.

Ahmed's 2026-12-19 screenshot is the whole diagnosis. A Korean narration
BOX -- white rectangle, thin dark border, white gutter around it -- came
back as two small Arabic pieces with Korean remnants showing between
them. r63 judged a bubble by line geometry (gap in line heights, overlap,
alignment, a size veto), tuned on English manhwa lettering: Korean
narration sets its lines far apart inside a roomy box, the first line
short, and no line rule can tell that from two bubbles without also
merging two bubbles. He said it plainly: not more examples, never split,
all languages. So grouping stops guessing from the lettering and reads
the page. The bubble is drawn on the page; find the drawing.

Enclosure first (BubbleEnclosure, page level, after the tiles are back
together and seam duplicates are dropped):

- The page is downscaled once (480 wide at most, 3M pixels at most) and
  its pixels read once. No OpenCV, no new dependency, no extra OCR or
  network call.
- For each OCR block not already inside a found bubble, the interior
  colour is the dominant coarse bucket in the block's box plus a pad of
  its own whitespace (bold lettering alone can outvote its background).
  A 4-connected flood fill of that colour (30 per channel) starts from a
  seed INSIDE the glyph box -- the one place guaranteed to be inside the
  bubble, so a white box on a white gutter floods the box, not the
  gutter, because the thin border is a wall even downscaled. Up to three
  seeds, because a centre seed can land in a glyph counter.
- Guards, because a panel and a gutter are also uniform regions: the
  flood aborts the moment it is wider than 98.5% of the page, taller
  than 1.8 page widths or larger than 1.6 page widths squared (a gutter
  trips the width cap almost at once); a region touching both page
  sides, the page top or bottom, or its search window is unbounded and
  rejected; the boundary must be a real edge (45%+ of it strongly
  different from the interior, text boxes excluded, so a gradient sky
  fails); the tail-trimmed core (rows/columns under 28% of the widest
  are the tail) must be at least 60% full, so rectangles (~90%) and
  ovals (~72%) pass and irregular art does not; and the region must
  actually contain the block that seeded it.
- Every OCR block whose box is at least 30% covered by the region's mask
  is the same bubble: one block, reading order top to bottom, whatever
  the language, line gaps, caps, punctuation or size differences.
- Anything not enclosed -- narration straight on a white gutter, display
  lettering on art, a gradient or spiky bubble the guards refuse -- goes
  to the r63 BubbleGrouping exactly as before. Any failure of the whole
  pass (a hardware bitmap, an allocation) falls back the same way. This
  layer can only join what a border joins; it never splits, drops or
  rewrites a block.

Tiles and seams: detection runs on the whole page bitmap after
mapToPage, so a box a tile seam cut is seen whole, and dedupe plus
dropDuplicateBlocks now run BEFORE grouping instead of only downstream,
so the seam's second copy of a line cannot be merged in as a repeated
line. They still run downstream too, unchanged.

The patch: an enclosed block carries its bubble's core rectangle, shape
(rectangle at 80%+ fill, oval below) and sampled interior colour,
through the cache JSON. The renderer paints the whole interior in that
colour -- rectangle or oval, inset a hair so the border the flood
stopped at stays drawn -- with no feather crossing the border, so no
remnant can show between the lines. The Arabic is centred in the
interior (oval text inset 13%/11%, box 3.5%/4%), may grow only inside
it, and is capped near the original lettering's size (1.35 line
heights, times the user's scale) so a short line in a roomy box is not
shouted at box width. r63's never-clipped fitting is untouched. Text
rectangles stay text rectangles -- the bubble rides in its own fields --
so renderer overlap merging and dedupe see exactly the boxes they saw
before.

Speed, Ahmed's number one: one downscale and one getPixels per page,
each bubble's interior visited once (blocks already inside a found
bubble are skipped), rejected floods capped and gutters aborted on
width. A 480x3000 page is roughly 1.4M pixels read plus the interiors;
on the vivo that is tens of milliseconds of IntArray work against OCR
and network measured in seconds, and fewer blocks means fewer q values
in the same one Google request. Estimate, not a phone measurement.

TRANSLATION_VERSION 6 -> 7: loose and pinned pages retranslate once;
archived CBZ chapters keep their text until he translates them again.
RENDER_VERSION is left alone -- old stored blocks carry no bubble, so
redrawing them would change nothing and only cost work.

Unchanged: whole chapters on the free keyless engine, one q per bubble,
Gemini kept for reader pages and never a chapter, فصحى, English/Korean
source, name memory, crop re-reads, r63 renderer/grouping as fallback.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
BLOCK = MT + 'TranslateBlock.kt'
ENGINE = MT + 'PageTranslationEngine.kt'
RENDERER = MT + 'TranslateRenderer.kt'
CACHE = MT + 'TranslateCache.kt'


def die(message):
    print('r66: ' + message)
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
        die(f'{path}: anchor found {found} times, expected {count}: {old[:110]!r}')
    write(path, text.replace(old, new))


if 'object BubbleEnclosure' in read(BLOCK):
    print('r66: enclosure grouping already applied, refusing to apply it twice')
    sys.exit(0)

# ------------------------------------------------------------ the block model
# The text rectangle stays the text rectangle; the bubble rides beside it.

rep(BLOCK, '''package org.skepsun.kototoro.reader.mangatranslate
''', '''package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sqrt
''')

rep(BLOCK, '''    /** The block's own gap between line boxes, same units; 0 for one line. */
    val lineGap: Float = 0f,
) {''', '''    /** The block's own gap between line boxes, same units; 0 for one line. */
    val lineGap: Float = 0f,
    /**
     * The drawn bubble or box this block was found inside, normalised to
     * the page, tail trimmed; -1 when no enclosure was proved. Kept apart
     * from the text rectangle above on purpose: dedupe and the renderer's
     * overlap merging must go on seeing glyph boxes, or two bubbles whose
     * tails cross would start eating each other.
     */
    val bubbleLeft: Float = -1f,
    val bubbleTop: Float = -1f,
    val bubbleRight: Float = -1f,
    val bubbleBottom: Float = -1f,
    /** 0 = none, 1 = rectangle (a narration box), 2 = oval (a bubble). */
    val bubbleShape: Int = 0,
    /** The interior colour the flood fill read, ARGB; 0 when none. */
    val bubbleColor: Int = 0,
) {''')

# ------------------------------------------------------- the enclosure finder

ENCLOSURE = r'''

/**
 * A bubble is drawn on the page, so grouping reads the drawing instead of
 * guessing from the lettering.
 *
 * Line geometry cannot do this in every language: Korean narration sets
 * its lines far apart inside a roomy white box, the first line short, and
 * any gap rule wide enough to join that box also joins two English
 * bubbles. The border has no such problem. For each OCR block the interior
 * colour around its glyphs is flooded from a seed inside the glyph box --
 * the one place guaranteed to be inside the bubble, so a white box on a
 * white gutter floods the box and stops at its thin border, never the
 * gutter. A region that is bounded, regular and edged like a bubble takes
 * every block its mask covers, as one block in reading order, whatever the
 * language, gaps, caps or lettering sizes. Everything else -- narration
 * straight on a gutter, display text on art, a gradient bubble -- is
 * handed to [BubbleGrouping] exactly as before.
 *
 * Page level, after the tiles are back together, so a box a tile seam cut
 * is seen whole. One downscale, one pixel read, each interior visited
 * once, rejected floods capped: tens of milliseconds against OCR and
 * network measured in seconds, and no extra OCR or request at all.
 */
object BubbleEnclosure {

    fun group(
        bitmap: Bitmap,
        blocks: List<TranslateBlock>,
        fallback: (List<TranslateBlock>) -> List<TranslateBlock>,
    ): List<TranslateBlock> {
        if (blocks.isEmpty()) return blocks
        // A hardware bitmap, an allocation, anything: the page is grouped
        // the r63 way rather than not at all.
        return runCatching { groupEnclosed(bitmap, blocks, fallback) }
            .getOrElse { fallback(blocks) }
    }

    private class Page(val pixels: IntArray, val width: Int, val height: Int)

    private class Region(
        val left: Int,
        val top: Int,
        val right: Int,
        val bottom: Int,
        val coreLeft: Int,
        val coreTop: Int,
        val coreRight: Int,
        val coreBottom: Int,
        val mask: java.util.BitSet,
        val windowTop: Int,
        val shape: Int,
        val color: Int,
    )

    private fun groupEnclosed(
        bitmap: Bitmap,
        blocks: List<TranslateBlock>,
        fallback: (List<TranslateBlock>) -> List<TranslateBlock>,
    ): List<TranslateBlock> {
        var scale = minOf(1f, ENCLOSURE_WIDTH.toFloat() / bitmap.width)
        val pixelsAtScale = bitmap.width * scale * bitmap.height * scale
        if (pixelsAtScale > ENCLOSURE_MAX_PIXELS) {
            scale *= sqrt(ENCLOSURE_MAX_PIXELS / pixelsAtScale)
        }
        val width = (bitmap.width * scale).roundToInt().coerceAtLeast(1)
        val height = (bitmap.height * scale).roundToInt().coerceAtLeast(1)
        val scaled = if (width == bitmap.width && height == bitmap.height) {
            bitmap
        } else {
            Bitmap.createScaledBitmap(bitmap, width, height, true)
        }
        val pixels = IntArray(width * height)
        try {
            scaled.getPixels(pixels, 0, width, 0, 0, width, height)
        } finally {
            if (scaled !== bitmap) scaled.recycle()
        }
        val page = Page(pixels, width, height)
        val boxes = blocks.map {
            floatArrayOf(it.left * width, it.top * height, it.right * width, it.bottom * height)
        }
        val assigned = BooleanArray(blocks.size)
        val out = ArrayList<TranslateBlock>()
        var joined = 0
        for (index in blocks.indices) {
            if (assigned[index]) continue
            val region = detect(page, boxes[index], boxes) ?: continue
            val members = ArrayList<Int>()
            for (other in blocks.indices) {
                if (assigned[other]) continue
                if (other == index || coverage(page, region, boxes[other]) >= 0.30f) {
                    members += other
                }
            }
            for (member in members) assigned[member] = true
            joined += members.size - 1
            val lines = members.map { blocks[it] }
                .sortedWith(compareBy({ it.top }, { it.left }))
            out += TranslateBlock(
                original = lines.joinToString(" ") { it.original }
                    .replace(Regex("\\s+"), " ").trim(),
                translated = "",
                left = lines.minOf { it.left },
                top = lines.minOf { it.top },
                right = lines.maxOf { it.right },
                bottom = lines.maxOf { it.bottom },
                // The largest lettering in the bubble: the renderer caps
                // the Arabic near it, and a small first line must not
                // shrink the whole box.
                lineHeight = lines.maxOf { it.lineHeight },
                lineGap = lines.maxOf { it.lineGap },
                bubbleLeft = region.coreLeft.toFloat() / width,
                bubbleTop = region.coreTop.toFloat() / height,
                bubbleRight = (region.coreRight + 1f) / width,
                bubbleBottom = (region.coreBottom + 1f) / height,
                bubbleShape = region.shape,
                bubbleColor = region.color,
            )
        }
        if (out.isEmpty()) return fallback(blocks)
        val rest = blocks.filterIndexed { index, _ -> !assigned[index] }
        TranslateStore.record(
            "enclosure bubbles=${out.size} joined=$joined fallback=${rest.size}",
        )
        return (out + fallback(rest)).sortedWith(compareBy({ it.top }, { it.left }))
    }

    /**
     * How much of an OCR box the region's mask covers, sampled on a grid.
     * The box's centre alone would be a coin toss -- it is often a glyph --
     * while the whitespace between glyphs is most of every line's box, and
     * a neighbouring bubble's line, however close its rectangle, is covered
     * by none of this mask.
     */
    private fun coverage(page: Page, region: Region, box: FloatArray): Float {
        val centreX = (box[0] + box[2]) / 2f
        val centreY = (box[1] + box[3]) / 2f
        if (centreX < region.left - 2 || centreX > region.right + 2 ||
            centreY < region.top - 2 || centreY > region.bottom + 2
        ) {
            return 0f
        }
        var hit = 0
        var total = 0
        for (iy in 0..8) {
            for (ix in 0..8) {
                val x = (box[0] + (box[2] - box[0]) * ix / 8f).toInt()
                val y = (box[1] + (box[3] - box[1]) * iy / 8f).toInt()
                total++
                if (x in 0 until page.width && y >= region.windowTop &&
                    region.mask.get((y - region.windowTop) * page.width + x)
                ) {
                    hit++
                }
            }
        }
        return if (total == 0) 0f else hit.toFloat() / total
    }

    /** The bubble around one OCR box, or null when no enclosure is proved. */
    private fun detect(page: Page, box: FloatArray, boxes: List<FloatArray>): Region? {
        val left = box[0].toInt().coerceAtLeast(0)
        val top = box[1].toInt().coerceAtLeast(0)
        val right = box[2].toInt().coerceAtMost(page.width - 1)
        val bottom = box[3].toInt().coerceAtMost(page.height - 1)
        if (right - left < 3 || bottom - top < 3) return null
        // The interior colour: the dominant coarse bucket in the box plus a
        // pad of the bubble's own whitespace, because bold lettering alone
        // can outvote its background inside the tight glyph box. No colour
        // holding a third of the samples is art, not a bubble.
        val pad = ((bottom - top) * 0.30f).toInt().coerceIn(4, 18)
        val sampleLeft = (left - pad).coerceAtLeast(0)
        val sampleTop = (top - pad).coerceAtLeast(0)
        val sampleRight = (right + pad).coerceAtMost(page.width - 1)
        val sampleBottom = (bottom + pad).coerceAtMost(page.height - 1)
        val counts = IntArray(512)
        val redSums = IntArray(512)
        val greenSums = IntArray(512)
        val blueSums = IntArray(512)
        var samples = 0
        var y = sampleTop
        while (y <= sampleBottom) {
            var x = sampleLeft
            while (x <= sampleRight) {
                val pixel = page.pixels[y * page.width + x]
                val red = (pixel shr 16) and 0xFF
                val green = (pixel shr 8) and 0xFF
                val blue = pixel and 0xFF
                val key = ((red shr 5) shl 6) or ((green shr 5) shl 3) or (blue shr 5)
                counts[key]++
                redSums[key] += red
                greenSums[key] += green
                blueSums[key] += blue
                samples++
                x += maxOf(1, (sampleRight - sampleLeft) / 40)
            }
            y += maxOf(1, (sampleBottom - sampleTop) / 40)
        }
        var best = 0
        for (key in counts.indices) if (counts[key] > counts[best]) best = key
        if (samples == 0 || counts[best].toFloat() / samples < ENCLOSURE_MIN_DOMINANT) {
            return null
        }
        val red = redSums[best] / counts[best]
        val green = greenSums[best] / counts[best]
        val blue = blueSums[best] / counts[best]
        fun matches(pixel: Int): Boolean =
            abs(((pixel shr 16) and 0xFF) - red) <= ENCLOSURE_TOLERANCE &&
                abs(((pixel shr 8) and 0xFF) - green) <= ENCLOSURE_TOLERANCE &&
                abs((pixel and 0xFF) - blue) <= ENCLOSURE_TOLERANCE
        // Seeds inside the glyph box only: centre first, then two corners,
        // because a centre seed can land in a glyph counter and flood a
        // letter. A seed in the pad could sit on the far side of the border.
        val candidates = ArrayList<Int>()
        var cy = top
        while (cy <= bottom) {
            var cx = left
            while (cx <= right) {
                if (matches(page.pixels[cy * page.width + cx])) {
                    candidates += cy * page.width + cx
                }
                cx += maxOf(1, (right - left) / 24)
            }
            cy += maxOf(1, (bottom - top) / 24)
        }
        if (candidates.isEmpty()) return null
        val targets = listOf(
            (box[0] + box[2]) / 2f to (box[1] + box[3]) / 2f,
            box[0] + (box[2] - box[0]) * 0.08f to box[1] + (box[3] - box[1]) * 0.08f,
            box[2] - (box[2] - box[0]) * 0.08f to box[3] - (box[3] - box[1]) * 0.08f,
        )
        val seeds = ArrayList<Int>()
        for ((targetX, targetY) in targets) {
            val seed = candidates.minByOrNull {
                val dx = it % page.width - targetX
                val dy = it / page.width - targetY
                dx * dx + dy * dy
            } ?: continue
            if (seed !in seeds) seeds += seed
        }
        for (seed in seeds) {
            val (region, unbounded) = flood(page, seed, red, green, blue, box, boxes)
            if (region != null) return region
            // A gutter or a panel: another seed in the same box floods the
            // same unbounded region, so do not pay for it again.
            if (unbounded) return null
        }
        return null
    }

    /**
     * One flood fill and every guard. The second answer says the region was
     * unbounded (a gutter, a panel, the page itself) rather than merely not
     * a bubble, so the caller stops trying seeds.
     */
    private fun flood(
        page: Page,
        seed: Int,
        red: Int,
        green: Int,
        blue: Int,
        box: FloatArray,
        boxes: List<FloatArray>,
    ): Pair<Region?, Boolean> {
        val width = page.width
        val seedY = seed / width
        val windowTop = (seedY - (width * 1.5f).toInt()).coerceAtLeast(0)
        val windowBottom = (seedY + (width * 1.5f).toInt()).coerceAtMost(page.height - 1)
        val mask = java.util.BitSet((windowBottom - windowTop + 1) * width)
        var stack = IntArray(4096)
        var sp = 0
        fun push(value: Int) {
            if (sp == stack.size) stack = stack.copyOf(stack.size * 2)
            stack[sp++] = value
        }
        fun difference(pixel: Int): Int = maxOf(
            abs(((pixel shr 16) and 0xFF) - red),
            abs(((pixel shr 8) and 0xFF) - green),
            abs((pixel and 0xFF) - blue),
        )
        var left = seed % width
        var right = left
        var top = seedY
        var bottom = seedY
        var area = 0
        var strong = 0
        var weak = 0
        mask.set((seedY - windowTop) * width + left)
        push(seed)
        fun visit(x: Int, y: Int) {
            if (x < 0 || x >= width || y < windowTop || y > windowBottom) return
            val bit = (y - windowTop) * width + x
            if (mask.get(bit)) return
            val pixel = page.pixels[y * width + x]
            if (difference(pixel) <= ENCLOSURE_TOLERANCE) {
                mask.set(bit)
                area++
                push(y * width + x)
                return
            }
            // The boundary, lettering excluded: glyph edges are strong
            // everywhere and would vouch for a gradient sky.
            val inText = boxes.any {
                x >= it[0] - 3f && x <= it[2] + 3f && y >= it[1] - 3f && y <= it[3] + 3f
            }
            if (!inText) {
                if (difference(pixel) > ENCLOSURE_STRONG) strong++ else weak++
            }
        }
        while (sp > 0) {
            val value = stack[--sp]
            val x = value % width
            val y = value / width
            if (x < left) left = x
            if (x > right) right = x
            if (y < top) top = y
            if (y > bottom) bottom = y
            // A gutter trips the width cap almost at once; nothing drawn as
            // a bubble is this wide, this tall or this large.
            if (right - left > width * 0.985f || bottom - top > width * 1.8f ||
                area > width * width * 1.6f
            ) {
                return null to true
            }
            visit(x - 1, y)
            visit(x + 1, y)
            visit(x, y - 1)
            visit(x, y + 1)
        }
        if ((top <= windowTop && windowTop > 0) ||
            (bottom >= windowBottom && windowBottom < page.height - 1)
        ) {
            return null to true
        }
        // The page's own edges: a gutter touches both sides, a panel its
        // top or bottom. One side alone may be a flush narration box.
        if (top <= 0 || bottom >= page.height - 1 || (left <= 1 && right >= width - 2)) {
            return null to true
        }
        // The region must contain the block that seeded it: a glyph counter
        // or a pocket of art beside the lettering does not.
        val slack = maxOf(3f, width * 0.02f)
        if (box[0] < left - slack || box[2] > right + slack ||
            box[1] < top - slack || box[3] > bottom + slack
        ) {
            return null to false
        }
        // A real edge all round. A border or the art a borderless bubble
        // sits on differs strongly; a smooth gradient just past the
        // tolerance does not.
        if (strong + weak == 0 ||
            strong.toFloat() / (strong + weak) < ENCLOSURE_MIN_STRONG
        ) {
            return null to false
        }
        // The core: rows and columns far narrower than the widest are the
        // tail, and the tail must not drag the patch or the text with it.
        val rows = IntArray(bottom - top + 1)
        val columns = IntArray(right - left + 1)
        var bit = mask.nextSetBit(0)
        while (bit >= 0) {
            rows[windowTop + bit / width - top]++
            columns[bit % width - left]++
            bit = mask.nextSetBit(bit + 1)
        }
        val maxRow = rows.maxOrNull() ?: 0
        val maxColumn = columns.maxOrNull() ?: 0
        val coreTop = top + rows.indices.first { rows[it] >= maxRow * 0.28f }
        val coreBottom = top + rows.indices.last { rows[it] >= maxRow * 0.28f }
        val coreLeft = left + columns.indices.first { columns[it] >= maxColumn * 0.28f }
        val coreRight = left + columns.indices.last { columns[it] >= maxColumn * 0.28f }
        val coreWidth = coreRight - coreLeft + 1
        val coreHeight = coreBottom - coreTop + 1
        if (coreWidth < 18 || coreHeight < 12 || coreHeight > coreWidth * 4.5f) {
            return null to false
        }
        var inside = 0
        bit = mask.nextSetBit(0)
        while (bit >= 0) {
            val x = bit % width
            val y = windowTop + bit / width
            if (x in coreLeft..coreRight && y in coreTop..coreBottom) inside++
            bit = mask.nextSetBit(bit + 1)
        }
        // Rectangles come out near 90% full, ovals near 72%, lettering and
        // all; irregular art and spiky shout bubbles fall under the floor
        // and keep the old grouping, which already handled them.
        val fill = inside.toFloat() / (coreWidth * coreHeight)
        if (fill < ENCLOSURE_MIN_FILL) return null to false
        return Region(
            left, top, right, bottom, coreLeft, coreTop, coreRight, coreBottom,
            mask, windowTop,
            shape = if (fill >= ENCLOSURE_RECT_FILL) 1 else 2,
            color = (255 shl 24) or (red shl 16) or (green shl 8) or blue,
        ) to false
    }

    /** Downscaled page width: a 2px border at 1080 is still a wall at 480. */
    private const val ENCLOSURE_WIDTH = 480
    private const val ENCLOSURE_MAX_PIXELS = 3000000

    /** Interior colour tolerance per channel: JPEG noise yes, a border no. */
    private const val ENCLOSURE_TOLERANCE = 30

    /** A boundary pixel this far from the interior is a real edge. */
    private const val ENCLOSURE_STRONG = 52
    private const val ENCLOSURE_MIN_FILL = 0.60f
    private const val ENCLOSURE_MIN_STRONG = 0.45f
    private const val ENCLOSURE_RECT_FILL = 0.80f
    private const val ENCLOSURE_MIN_DOMINANT = 0.32f
}
'''

rep(BLOCK, '''        return groups
    }
}
''', '''        return groups
    }
}
''' + ENCLOSURE)

# ------------------------------------------------------------- the page layer
# Whole page, seam duplicates dropped first, r63 grouping as the fallback.

rep(ENGINE, '''            val grouped = groupBubbles(readable)
            if (grouped.size != readable.size) {
                TranslateStore.record("merged ${readable.size}->${grouped.size} bubbles")
            }
            grouped''', '''            // Seam copies go before grouping, not only downstream: a line
            // two tiles both read must not be merged into its own bubble as
            // a repeated line. Then the drawn bubble decides -- every line
            // inside one border is one block, in every language -- and
            // whatever no border encloses keeps the line-geometry rule.
            val unique = TranslateTextCleanup.dropDuplicateBlocks(dedupe(readable))
            val grouped = BubbleEnclosure.group(bitmap, unique) { groupBubbles(it) }
            if (grouped.size != readable.size) {
                TranslateStore.record("merged ${readable.size}->${grouped.size} bubbles")
            }
            grouped''')

# ---------------------------------------------------------------- the patch
# The whole interior, in its own colour, border left drawn.

rep(RENDERER, '''        /** The original bubble colour sampled under this group; the patch is filled with it. */
        val fillColor: Int,
    )''', '''        /** The original bubble colour sampled under this group; the patch is filled with it. */
        val fillColor: Int,
    ) {
        /**
         * A proved bubble's interior and shape (1 rectangle, 2 oval): the
         * patch is exactly this, not the text box with a reach, so no
         * original lettering can show between the lines and no feather
         * crosses the border.
         */
        var patchRect: RectF? = null
        var patchShape: Int = 0
    }''')

rep(RENDERER, '''            val pad = max(4f, min(group.rect.width(), group.rect.height()) * 0.06f)
            // The bubble's own colour, read from the untouched page before any patch is drawn:
            // a black bubble stays black instead of getting a white box pasted into it.
            val fillColor = sampleBubbleColor(source, group.rect)
            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor,
                groups.filter { it !== group }.map { it.rect },
                output.width, output.height,
            ) ?: continue
            placed += item''', '''            val pad = max(4f, min(group.rect.width(), group.rect.height()) * 0.06f)
            // A bubble the page itself proved. Its interior is where the
            // Arabic lives -- centred, allowed to grow only inside it --
            // and its own colour is the patch, read by the flood fill that
            // found it rather than guessed from a ring.
            val enclosed = group.blocks.singleOrNull()?.takeIf {
                it.bubbleShape != 0 && it.bubbleRight > it.bubbleLeft &&
                    it.bubbleBottom > it.bubbleTop
            }
            var bubble: RectF? = null
            var interior: RectF? = null
            if (enclosed != null) {
                val rect = RectF(
                    enclosed.bubbleLeft * output.width,
                    enclosed.bubbleTop * output.height,
                    enclosed.bubbleRight * output.width,
                    enclosed.bubbleBottom * output.height,
                )
                bubble = rect
                // An oval's text keeps clear of its curve; a box's may use
                // nearly all of it.
                val insetX = rect.width() * if (enclosed.bubbleShape == 2) 0.13f else 0.035f
                val insetY = rect.height() * if (enclosed.bubbleShape == 2) 0.11f else 0.04f
                interior = RectF(
                    rect.left + insetX, rect.top + insetY,
                    rect.right - insetX, rect.bottom - insetY,
                )
            }
            val box = interior?.let { inside ->
                // Roomier than the glyphs, centred in the bubble, but not
                // the whole interior at once: growth stages earn the rest
                // only when the text really gets bigger.
                val width = min(
                    inside.width(),
                    max(group.rect.width() * 1.30f, inside.width() * 0.80f),
                )
                val height = min(
                    inside.height(),
                    max(group.rect.height() * 1.25f, inside.height() * 0.72f),
                )
                RectF(
                    inside.centerX() - width / 2f, inside.centerY() - height / 2f,
                    inside.centerX() + width / 2f, inside.centerY() + height / 2f,
                )
            } ?: group.rect
            // The bubble's own colour, read from the untouched page before any patch is drawn:
            // a black bubble stays black instead of getting a white box pasted into it.
            val fillColor = enclosed?.bubbleColor?.takeIf { it != 0 }
                ?: sampleBubbleColor(source, group.rect)
            // A short line in a roomy box keeps something like the
            // lettering's own size instead of filling the box.
            val letteringCap = if (enclosed != null && enclosed.lineHeight > 0f) {
                enclosed.lineHeight * output.height * 1.35f * scale
            } else {
                0f
            }
            val item = layoutBlock(
                group.text, box, pad, typeface, scale, fillColor,
                groups.filter { it !== group }.map { it.rect },
                output.width, output.height,
                bounds = interior, letteringCap = letteringCap,
            ) ?: continue
            val bubbleRect = bubble
            if (bubbleRect != null && enclosed != null) {
                // Inset a hair: the flood stopped at the border, and the
                // border stays drawn.
                val insetX = max(1.5f, bubbleRect.width() * 0.008f)
                val insetY = max(1.5f, bubbleRect.height() * 0.008f)
                item.patchRect = RectF(
                    bubbleRect.left + insetX, bubbleRect.top + insetY,
                    bubbleRect.right - insetX, bubbleRect.bottom - insetY,
                )
                item.patchShape = enclosed.bubbleShape
            }
            placed += item''')

rep(RENDERER, '''            for (item in placed) {
                val reach = item.pad * 1.5f''', '''            for (item in placed) {
                val enclosedPatch = item.patchRect
                if (enclosedPatch != null) {
                    // The whole interior in its own colour, hard-edged: a
                    // feather here would smear the border, and a patch that
                    // stops at the text box is what left Korean showing
                    // between two Arabic pieces.
                    background.color = item.fillColor
                    background.maskFilter = null
                    if (item.patchShape == 2) {
                        canvas.drawOval(enclosedPatch, background)
                    } else {
                        val radius = min(enclosedPatch.width(), enclosedPatch.height()) * 0.06f
                        canvas.drawRoundRect(enclosedPatch, radius, radius, background)
                    }
                    continue
                }
                val reach = item.pad * 1.5f''')

rep(RENDERER, '''        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
    ): Placed? {''', '''        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
        bounds: RectF? = null,
        letteringCap: Float = 0f,
    ): Placed? {''')

rep(RENDERER, '''        val limits = growthLimits(box, neighbours, pageWidth, pageHeight)''',
    '''        // A proved bubble fences its own text; neighbours and the page
        // fence everything else.
        val limits = bounds ?: growthLimits(box, neighbours, pageWidth, pageHeight)''')

rep(RENDERER, '''            val fit = fitIn(text, rect, pad, paint, scale, fillColor, MIN_TEXT_SIZE) ?: continue''',
    '''            val fit = fitIn(text, rect, pad, paint, scale, fillColor, MIN_TEXT_SIZE, letteringCap) ?: continue''')

rep(RENDERER, '''        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE)''',
    '''        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE, letteringCap)''')

rep(RENDERER, '''        fillColor: Int,
        floor: Float,
    ): Placed? {''', '''        fillColor: Int,
        floor: Float,
        letteringCap: Float = 0f,
    ): Placed? {''')

rep(RENDERER, '''        val sizeCap = max(MAX_TEXT_SIZE, box.width() * 0.22f)''',
    '''        // Inside a proved bubble the original lettering caps the size: a
        // roomy Korean box must not shout a short line at box width.
        val sizeCap = if (letteringCap > 0f) {
            min(max(MAX_TEXT_SIZE, box.width() * 0.22f), max(letteringCap, floor))
        } else {
            max(MAX_TEXT_SIZE, box.width() * 0.22f)
        }''')

# ---------------------------------------------------------------- the cache
# The bubble travels with the block; loose pages retranslate once.

rep(CACHE, '''        for (b in blocks) {
            arr.put(
                JSONObject()
                    .put("o", b.original)
                    .put("t", b.translated)
                    .put("l", b.left.toDouble())
                    .put("u", b.top.toDouble())
                    .put("r", b.right.toDouble())
                    .put("d", b.bottom.toDouble()),
            )
        }''', '''        for (b in blocks) {
            val obj = JSONObject()
                .put("o", b.original)
                .put("t", b.translated)
                .put("l", b.left.toDouble())
                .put("u", b.top.toDouble())
                .put("r", b.right.toDouble())
                .put("d", b.bottom.toDouble())
                .put("lh", b.lineHeight.toDouble())
            // The drawn bubble, when one was proved, so a page redrawn from
            // the cache patches the same interior it patched the first time.
            if (b.bubbleShape != 0) {
                obj.put("bl", b.bubbleLeft.toDouble())
                    .put("bu", b.bubbleTop.toDouble())
                    .put("br", b.bubbleRight.toDouble())
                    .put("bd", b.bubbleBottom.toDouble())
                    .put("bs", b.bubbleShape)
                    .put("bc", b.bubbleColor)
            }
            arr.put(obj)
        }''')

rep(CACHE, '''                right = o.optDouble("r").toFloat(),
                bottom = o.optDouble("d").toFloat(),
            )''', '''                right = o.optDouble("r").toFloat(),
                bottom = o.optDouble("d").toFloat(),
                lineHeight = o.optDouble("lh", 0.0).toFloat(),
                bubbleLeft = o.optDouble("bl", -1.0).toFloat(),
                bubbleTop = o.optDouble("bu", -1.0).toFloat(),
                bubbleRight = o.optDouble("br", -1.0).toFloat(),
                bubbleBottom = o.optDouble("bd", -1.0).toFloat(),
                bubbleShape = o.optInt("bs", 0),
                bubbleColor = o.optInt("bc", 0),
            )''')

rep(CACHE, '''        const val TRANSLATION_VERSION = 6''',
    '''        // r66: the drawn bubble decides grouping, so a loose page split
        // by line geometry is read once more. CBZ chapters keep theirs.
        const val TRANSLATION_VERSION = 7''')

print('r66: enclosure-first grouping, whole-interior patch, tv 7')
