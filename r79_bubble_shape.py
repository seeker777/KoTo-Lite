#!/usr/bin/env python3
"""KoTo Lite r79: the patch takes the bubble's own shape, and text stays inside it.

Ahmed (2026-12-21): an oval balloon must get an oval, not a rectangle; a
rectangular balloon stays rectangular. He also likes enlarging the font, and
approved the bubble itself growing a little, in the same shape and colour, up
to a reasonable limit -- very long text shrinks the font a bit instead of the
bubble swallowing the page.

What broke containment was r72: it removed the min(scale, 1f) cap on the
"comfortable" target, so the rectangular box kept growing through the growth
stages into the oval's curved parts, and its 1-100 slider inflated the scale
(normal 1.0 -> 1.17, large 1.15 -> 1.50). r78 only removed the blur, which
made the rectangle's edge clean but did not contain the text.

r79, renderer only:
1. The pre-r72 cap is restored: comfortable uses min(scale, 1f), so the box
   no longer auto-grows just because the slider is high.
2. Shape is detected cheaply from the untouched page around the OCR box, in
   the sampled fill colour: at a few expansions, mid-edges in the fill with
   corners outside it means oval; corners in the fill means rectangle;
   anything ambiguous (white bubble on a white gutter, decorated, low
   confidence) falls back to the old rectangular behaviour.
3. Oval: the patch is drawn as an oval in the sampled colour, expanded
   enough to cover the original lettering, and the text is laid out with
   per-line indents from the ellipse chord at each line's height -- short
   lines at the top and bottom, wide in the middle -- iterated until the
   line count settles. The existing line-by-line fit check still vetoes any
   size that does not truly fit, so text never escapes.
4. Enlarging the font past the default grows the bubble itself, same shape
   and colour, bounded at +35% and still fenced by the neighbour/page limits.
   Past that, the fit search shrinks the font instead.
5. Rectangle and ambiguous bubbles keep the r78 crisp rounded rect.

Untouched: translation, grouping (r77), bold levels and halo (r76), crisp
edge (r78), legible floor, colours. RENDER_VERSION 11 -> 12 redraws loose
pages; archived CBZ chapters still need deleting and re-translating.

Honest limits: shape detection is a colour heuristic, not outline tracing;
a white oval on a white gutter reads as rectangle (invisible either way),
decorated/spiky bubbles fall back, and the oval is our ellipse around the
text box, not the artist's exact border or tail. Not phone-tested.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
RENDERER = MT + 'TranslateRenderer.kt'
CACHE = MT + 'TranslateCache.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r79: ' + message)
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


# --- Placed carries the shape ------------------------------------------------
rep(RENDERER,
    '        val fillColor: Int,\n    )',
    '        val fillColor: Int,\n'
    '        /** r79: true when the original balloon is an oval, so ours is too. */\n'
    '        val oval: Boolean,\n'
    '    )')

# --- detect in render(), where the untouched page is in scope ---------------
rep(RENDERER,
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor, boldLevel,
                groups.filter { it !== group }.map { it.rect },
                output.width, output.height,
            ) ?: continue''',
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor, boldLevel,
                groups.filter { it !== group }.map { it.rect },
                output.width, output.height,
                detectOvalBubble(source, group.rect, fillColor),
            ) ?: continue''')

# --- signatures ---------------------------------------------------------------
rep(RENDERER,
    '''        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
    ): Placed? {''',
    '''        neighbours: List<RectF>,
        pageWidth: Int,
        pageHeight: Int,
        oval: Boolean,
    ): Placed? {''')

rep(RENDERER,
    '''        boldLevel: Int,
        floor: Float,
    ): Placed? {''',
    '''        boldLevel: Int,
        floor: Float,
        oval: Boolean,
    ): Placed? {''')

rep(RENDERER,
    'fitIn(text, rect, pad, paint, scale, fillColor, boldLevel, MIN_TEXT_SIZE)',
    'fitIn(text, rect, pad, paint, scale, fillColor, boldLevel, MIN_TEXT_SIZE, oval)')
rep(RENDERER,
    'fitIn(text, largest, pad, paint, scale, fillColor, boldLevel, HARD_MIN_TEXT_SIZE)',
    'fitIn(text, largest, pad, paint, scale, fillColor, boldLevel, HARD_MIN_TEXT_SIZE, oval)')

# --- pre-r72 cap back; bounded bubble growth only when he enlarges the font ---
rep(RENDERER,
    '        val comfortable = MIN_TEXT_SIZE * 1.45f * scale\n',
    '''        // r79: the pre-r72 cap is back. Without it a high slider kept the
        // rectangular box growing into the oval's curved parts. Enlarging the
        // font past the default (scale 1.17) instead grows the bubble itself,
        // same shape and colour, bounded at +35% and fenced by the neighbours;
        // past that the fit search shrinks the font rather than the bubble
        // swallowing the page.
        val comfortable = MIN_TEXT_SIZE * 1.45f * min(scale, 1f)
        val userGrow = ((scale - 1.17f) * 0.35f).coerceIn(0f, 0.35f)
        val baseBox = if (userGrow > 0f) grown(box, limits, userGrow, userGrow) else box
''')

rep(RENDERER,
    '''        var largest = box
        for ((growW, growH) in GROWTH_STAGES) {
            val rect = grown(box, limits, growW, growH)''',
    '''        var largest = baseBox
        for ((growW, growH) in GROWTH_STAGES) {
            val rect = grown(baseBox, limits, growW, growH)''')

# --- oval text: per-line chord indents ----------------------------------------
rep(RENDERER,
    '            val layout = buildLayout(text, paint, layoutWidth)\n',
    '            val layout = if (oval) buildOvalLayout(text, paint, layoutWidth, innerHeight)\n'
    '            else buildLayout(text, paint, layoutWidth)\n')

rep(RENDERER,
    '        return place(layouts[answer]!!, box, pad, candidates[answer], fillColor)',
    '        return place(layouts[answer]!!, box, pad, candidates[answer], fillColor, oval)')

# --- helpers + place() ---------------------------------------------------------
rep(RENDERER,
    '    private fun place(layout: StaticLayout, box: RectF, pad: Float, size: Float, fillColor: Int): Placed = Placed(',
    '''    /**
     * r79: is the original balloon an oval? Cheap colour test on the untouched
     * page: expand the OCR box a few times; mid-edges in the sampled fill with
     * the corners outside it is an oval, corners in the fill is a rectangle.
     * Ambiguous (white on a white gutter, decorated, spiky) returns false and
     * keeps the old rectangular behaviour instead of guessing.
     */
    private fun detectOvalBubble(source: Bitmap, rect: RectF, fillColor: Int): Boolean = runCatching {
        fun isFill(x: Float, y: Float): Boolean {
            val c = source.getPixel(
                x.toInt().coerceIn(0, source.width - 1),
                y.toInt().coerceIn(0, source.height - 1),
            )
            if (Color.alpha(c) < 128) return false
            val dr = Color.red(c) - Color.red(fillColor)
            val dg = Color.green(c) - Color.green(fillColor)
            val db = Color.blue(c) - Color.blue(fillColor)
            return dr * dr + dg * dg + db * db <= 60 * 60
        }
        for (f in listOf(0.18f, 0.35f, 0.55f, 0.75f)) {
            val l = rect.left - rect.width() * f / 2f
            val r = rect.right + rect.width() * f / 2f
            val t = rect.top - rect.height() * f / 2f
            val b = rect.bottom + rect.height() * f / 2f
            val cx = (l + r) / 2f
            val cy = (t + b) / 2f
            val corners = listOf(l to t, r to t, l to b, r to b).count { isFill(it.first, it.second) }
            val mids = listOf(cx to t, cx to b, l to cy, r to cy).count { isFill(it.first, it.second) }
            // No early rectangle verdict: a small expansion is still inside
            // an oval, corners and all. Only the oval signature decides;
            // everything else falls through to the rectangular behaviour.
            if (mids >= 3 && corners <= 1) return@runCatching true
        }
        false
    }.getOrDefault(false)

    /**
     * r79: text that takes the oval's shape. Each line gets indents from the
     * ellipse chord at its own height -- short at the top and bottom, wide in
     * the middle -- iterated because the indents can change the line count.
     * The caller's line-by-line fit check still decides whether a size fits.
     */
    private fun buildOvalLayout(
        text: String,
        paint: TextPaint,
        width: Int,
        innerHeight: Float,
    ): StaticLayout {
        var layout = buildLayout(text, paint, width)
        repeat(3) {
            val lines = layout.lineCount
            if (lines <= 1) return layout
            val top = (innerHeight - layout.height) / 2f
            val indents = IntArray(lines)
            for (i in 0 until lines) {
                val lineTop = top + layout.getLineTop(i)
                val lineBottom = top + layout.getLineBottom(i)
                val y = max(
                    kotlin.math.abs(lineTop - innerHeight / 2f),
                    kotlin.math.abs(lineBottom - innerHeight / 2f),
                )
                val ratio = (y / (innerHeight * 0.66f)).coerceIn(0f, 0.98f)
                val chord = width * 1.32f * kotlin.math.sqrt(1f - ratio * ratio)
                val allowed = min(width.toFloat(), chord).coerceAtLeast(width * 0.35f)
                indents[i] = ((width - allowed) / 2f).toInt()
            }
            val builder = StaticLayout.Builder.obtain(text, 0, text.length, paint, width)
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .setLineSpacing(0f, 1.12f)
                .setIndents(indents, indents)
            builder.setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY)
            builder.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE)
            val next = builder.build()
            if (next.lineCount == lines) return next
            layout = next
        }
        return layout
    }

    private fun place(layout: StaticLayout, box: RectF, pad: Float, size: Float, fillColor: Int, oval: Boolean): Placed = Placed(''')

rep(RENDERER,
    '        fillColor = fillColor,\n    )',
    '        fillColor = fillColor,\n        oval = oval,\n    )')

# --- patch: oval for an oval, crisp rect otherwise ----------------------------
rep(RENDERER,
    '''                background.color = item.fillColor
                background.maskFilter = null
                canvas.drawRoundRect(
                    patchLeft + inset, patchTop + inset,
                    patchRight - inset, patchBottom - inset,
                    radius, radius, background,
                )''',
    '''                background.color = item.fillColor
                background.maskFilter = null
                if (item.oval) {
                    // r79: an oval balloon gets an oval. Expanded past the text
                    // box so the ellipse still covers the original lettering
                    // near its corners, in the bubble's own sampled colour.
                    val growX = (item.right - item.left) * 0.16f + item.pad
                    val growY = (item.bottom - item.top) * 0.16f + item.pad
                    canvas.drawOval(
                        max(0f, item.left - growX), max(0f, item.top - growY),
                        min(output.width.toFloat(), item.right + growX),
                        min(output.height.toFloat(), item.bottom + growY),
                        background,
                    )
                } else {
                    canvas.drawRoundRect(
                        patchLeft + inset, patchTop + inset,
                        patchRight - inset, patchBottom - inset,
                        radius, radius, background,
                    )
                }''')

# --- cache + version ------------------------------------------------------------
rep(CACHE, '        const val RENDER_VERSION = 11\n',
    '        const val RENDER_VERSION = 12\n')

gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1367') != 1:
    die('expected versionCode 1367 from r78')
write(GRADLE, gradle.replace('\t\tversionCode = 1367', '\t\tversionCode = 1368'))

# --- post-conditions -------------------------------------------------------------
renderer = read(RENDERER)
for token in ('detectOvalBubble(source, group.rect, fillColor)',
              'buildOvalLayout(text, paint, layoutWidth, innerHeight)',
              'canvas.drawOval(',
              'MIN_TEXT_SIZE * 1.45f * min(scale, 1f)',
              'coerceIn(0f, 0.35f)',
              'setIndents(indents, indents)',
              # r76/r78 must survive
              'applyBoldLevel(boldLevel, candidates[index])',
              'setShadowLayer(max(1.5f, size * 0.10f)',
              'background.maskFilter = null'):
    if token not in renderer:
        die('renderer missing ' + token)
if 'BlurMaskFilter(' in renderer:
    die('the blurred patch pass returned')
if 'RENDER_VERSION = 12' not in read(CACHE):
    die('render version not bumped')
if read(GRADLE).count('versionCode = 1368') != 1:
    die('version not bumped')
for opening, closing in (('{', '}'), ('(', ')')):
    if renderer.count(opening) != renderer.count(closing):
        die('renderer unbalanced %s%s' % (opening, closing))

print('r79: oval bubbles get an oval with chord-width lines, rect unchanged, '
      'pre-r72 cap back, bounded bubble growth with the font, render version 12')
