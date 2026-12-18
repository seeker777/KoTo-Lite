#!/usr/bin/env python3
"""KoTo Lite r45: bubbles keep their colour, chapter rows lose the outline marks.

Two things Ahmed asked for from screenshots:

1. The translated Arabic was always drawn in a white box, even inside a
   black speech bubble. The renderer now samples the original bubble colour
   from the page image inside each text block (the dominant colour, so the
   original text strokes cannot skew it), fills the patch with that colour,
   and picks black or white Arabic text by contrast. RENDER_VERSION is
   bumped so a cached page that is not yet archived in a finished chapter's
   CBZ is drawn again from its saved blocks on reopen; archived chapters
   keep their stored pages until they are translated again, and nothing
   stored is wiped.

2. Every chapter row wore an outline translate icon. That mark is gone for
   chapters with no translation; the filled badge on a translated chapter
   (and the progress ring while one is running or half done) stays. The
   translate action itself is untouched: it still lives in the selection
   toolbar and its overflow menu ("Translate chapter"), which never
   depended on the row icon.
"""
import sys

RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
CACHE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateCache.kt'
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
CARD = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterItemCard.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r45: ' + message)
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


def need(path, fragment):
    if fragment not in read(path):
        die('%s: missing %r' % (path, fragment))


def absent(path, fragment):
    if fragment in read(path):
        die('%s: still contains %r' % (path, fragment))


# --- 1. The patch takes the bubble's own colour ---------------------------

# Placed remembers the colour sampled for its group.
rep(RENDERER, """    private class Placed(
        val layout: StaticLayout,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val pad: Float,
        val size: Float,
    )""", """    private class Placed(
        val layout: StaticLayout,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val pad: Float,
        val size: Float,
        /** The original bubble colour sampled under this group; the patch is filled with it. */
        val fillColor: Int,
    )""")

# Sample before layout (the text colour depends on the fill), and stop
# painting every patch white.
rep(RENDERER, """        val output = source.copy(Bitmap.Config.ARGB_8888, true) ?: source
        val canvas = Canvas(output)
        val background = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            alpha = 255
        }
        val groups = merge(blocks, output.width, output.height)
        val placed = ArrayList<Placed>(groups.size)
        for (group in groups) {
            val pad = max(3f, min(group.rect.width(), group.rect.height()) * 0.05f)
            val item = layoutBlock(group.text, group.rect, pad, typeface, scale) ?: continue
            placed += item
        }""", """        val output = source.copy(Bitmap.Config.ARGB_8888, true) ?: source
        val canvas = Canvas(output)
        val background = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            alpha = 255
        }
        val groups = merge(blocks, output.width, output.height)
        val placed = ArrayList<Placed>(groups.size)
        for (group in groups) {
            val pad = max(3f, min(group.rect.width(), group.rect.height()) * 0.05f)
            // The bubble's own colour, read from the untouched page before any patch is drawn:
            // a black bubble stays black instead of getting a white box pasted into it.
            val fillColor = sampleBubbleColor(source, group.rect)
            val item = layoutBlock(group.text, group.rect, pad, typeface, scale, fillColor) ?: continue
            placed += item
        }""")

rep(RENDERER, """                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                canvas.drawRoundRect(patchLeft, patchTop, patchRight, patchBottom, radius, radius, background)""",
    """                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                background.color = item.fillColor
                canvas.drawRoundRect(patchLeft, patchTop, patchRight, patchBottom, radius, radius, background)""")

# layoutBlock takes the fill, derives the text colour from it, and hands the
# fill on to Placed through place().
rep(RENDERER, """    private fun layoutBlock(
        text: String,
        box: RectF,
        pad: Float,
        typeface: Typeface,
        scale: Float,
    ): Placed? {""", """    private fun layoutBlock(
        text: String,
        box: RectF,
        pad: Float,
        typeface: Typeface,
        scale: Float,
        fillColor: Int,
    ): Placed? {""")

rep(RENDERER, """        val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.BLACK""", """        val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
            // White Arabic on a dark bubble, black on a light one.
            color = textColorFor(fillColor)""")

rep(RENDERER, 'return place(layout, box, pad, size)',
    'return place(layout, box, pad, size, fillColor)')
rep(RENDERER, 'fallback = place(layout, box, pad, size)',
    'fallback = place(layout, box, pad, size, fillColor)')

rep(RENDERER, """    private fun place(layout: StaticLayout, box: RectF, pad: Float, size: Float): Placed = Placed(
        layout = layout,
        left = box.left,
        top = box.top,
        right = box.right,
        bottom = box.bottom,
        pad = pad,
        size = size,
    )""", """    private fun place(layout: StaticLayout, box: RectF, pad: Float, size: Float, fillColor: Int): Placed = Placed(
        layout = layout,
        left = box.left,
        top = box.top,
        right = box.right,
        bottom = box.bottom,
        pad = pad,
        size = size,
        fillColor = fillColor,
    )

    /**
     * The colour of the bubble a block sits in: the dominant colour inside the block's own
     * rectangle on the untouched page. Pixels are bucketed coarsely and the fullest bucket wins,
     * averaged back to a real colour, so the original text strokes (a minority, in the opposite
     * colour) cannot pull the result, a gradient settles on its commonest shade, and a coloured
     * bubble keeps its colour. Anything unreadable falls back to the old white patch.
     */
    private fun sampleBubbleColor(source: Bitmap, rect: RectF): Int = runCatching {
        val left = rect.left.toInt().coerceIn(0, source.width - 1)
        val top = rect.top.toInt().coerceIn(0, source.height - 1)
        val right = rect.right.toInt().coerceIn(left + 1, source.width)
        val bottom = rect.bottom.toInt().coerceIn(top + 1, source.height)
        val stepX = max(1, (right - left) / 48)
        val stepY = max(1, (bottom - top) / 48)
        // bucket -> [count, red sum, green sum, blue sum]
        val buckets = HashMap<Int, LongArray>()
        var y = top
        while (y < bottom) {
            var x = left
            while (x < right) {
                val pixel = source.getPixel(x, y)
                if (Color.alpha(pixel) >= 128) {
                    val red = Color.red(pixel)
                    val green = Color.green(pixel)
                    val blue = Color.blue(pixel)
                    val key = ((red shr 4) shl 8) or ((green shr 4) shl 4) or (blue shr 4)
                    val bucket = buckets.getOrPut(key) { LongArray(4) }
                    bucket[0]++
                    bucket[1] += red
                    bucket[2] += green
                    bucket[3] += blue
                }
                x += stepX
            }
            y += stepY
        }
        val dominant = buckets.values.maxByOrNull { it[0] } ?: return@runCatching Color.WHITE
        val count = dominant[0].toInt()
        Color.rgb(
            (dominant[1] / count).toInt(),
            (dominant[2] / count).toInt(),
            (dominant[3] / count).toInt(),
        )
    }.getOrDefault(Color.WHITE)

    /** Black or white text, whichever contrasts more with [fillColor]. */
    private fun textColorFor(fillColor: Int): Int {
        fun linear(channel: Int): Double {
            val srgb = channel / 255.0
            return if (srgb <= 0.03928) srgb / 12.92 else Math.pow((srgb + 0.055) / 1.055, 2.4)
        }
        val luminance = 0.2126 * linear(Color.red(fillColor)) +
            0.7152 * linear(Color.green(fillColor)) +
            0.0722 * linear(Color.blue(fillColor))
        // 0.179 is where black and white text contrast equally; above it black wins.
        return if (luminance > 0.179) Color.BLACK else Color.WHITE
    }""")

# Cached pages from the white-box renderer are drawn again from their saved
# blocks (archived CBZ chapters are left exactly as stored).
rep(CACHE, 'const val RENDER_VERSION = 5', 'const val RENDER_VERSION = 6')

# The setting no longer paints white; say what it paints now.
rep(SETTINGS, 'title = "خلفية بيضاء",', 'title = "خلفية بلون البلونة",')
rep(SETTINGS, 'subtitle = "Paint a white box behind the Arabic text.",',
    'subtitle = "Paint the original bubble colour behind the Arabic text.",')

# --- 2. Chapter rows: only the filled badge stays --------------------------

rep(CARD, """            val translateEndsTheRow = onDownload == null
            onTranslate?.let { translate ->""", """            val translateEndsTheRow = onDownload == null
            // Only a chapter that has a translation (or one on its way) wears a mark: the filled
            // badge, its partial dot, or the progress ring. The outline icon that used to sit on
            // every row is gone; translating still lives in the selection toolbar and its menu.
            val showTranslateMark = item.isTranslated || item.isTranslationStale ||
                item.translationProgress != null
            (if (showTranslateMark) onTranslate else null)?.let { translate ->""")

# --- Version ---------------------------------------------------------------

rep(GRADLE, '\t\tversionCode = 1330', '\t\tversionCode = 1331')

# --- Assertions --------------------------------------------------------------

need(RENDERER, 'sampleBubbleColor(source, group.rect)')
need(RENDERER, 'background.color = item.fillColor')
need(RENDERER, 'color = textColorFor(fillColor)')
absent(RENDERER, 'color = Color.WHITE\n            alpha = 255')
need(CACHE, 'const val RENDER_VERSION = 6')
need(CARD, 'val showTranslateMark = item.isTranslated')
# The filled badge and the progress ring are still drawn.
need(CARD, '.background(MaterialTheme.colorScheme.primary)')
need(CARD, 'CircularProgressIndicator(')
# The row still offers translate/clear for a marked chapter.
need(CARD, 'onLongPress = { onClearTranslation?.invoke() }')

print('r45: bubble colour sampling + chapter-row marks cleaned, versionCode 1331')
