#!/usr/bin/env python3
"""KoTo Lite r73: the Arabic fills the bubble instead of stopping at a fixed size.

Ahmed, 2026-12-20, two screenshots: one bubble where the Arabic fills the space, three
lines edge to edge, and another page where the same kind of bubble holds ~20px text with
two thirds of the bubble empty. "انا عايزه يبقي زي كده في الصوره التانيه".

Why it happened: layoutBlock() stopped growing as soon as the text reached a fixed
target, MIN_TEXT_SIZE * 1.45f * scale -- about 20px at the shipped slider value of 40 --
and the box it grows from is the OCR box, which hugs the Korean lettering. Where the
artist drew small Korean inside a big bubble, the Arabic inherited that footprint and the
growth stages (+45% width, +70% height) were nowhere near enough to reach the bubble.

What changes:
1. No fixed target: the loop keeps every growth stage and keeps the largest layout that
   verifies, so the text is as big as the space allows instead of stopping at 20px.
2. A bubble limit: bubbleLimit() scans outward from the OCR box in each direction while
   the pixels along that edge still match the bubble's own colour, capped at 2.2x the box
   and by the neighbours/page. That is what lets the text reach the bubble's edge without
   walking out onto the artwork.
3. Growth stages extended to 1.0/1.35 so the box can actually get there.
4. The ceiling is the slider: sizeCap becomes MAX_TEXT_SIZE * scale, so 40 keeps today's
   look at the cap and 100 goes well past it, while fitIn still refuses any size whose
   layout does not sit inside the grown box, line by line.
5. The 10.5px floor and the "never draw what does not fit" rule are unchanged, and the
   patch is still drawn on the text rect rather than the whole bubble.

The page trail records how much the box grew, so a device log shows whether a page filled.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r73: ' + message)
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


# --- 1. the box may reach the bubble ---------------------------------------
rep(RENDERER,
    '        val limits = growthLimits(box, neighbours, pageWidth, pageHeight)',
    '        val limits = bubbleLimit(source, box, fillColor, growthLimits(box, neighbours, pageWidth, pageHeight))')

# --- 2. no fixed target size, and the slider is the ceiling -----------------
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
    '''        // r73: no fixed target. Stopping at MIN_TEXT_SIZE * 1.45 * scale (about 20px
        // at the default slider) is what left a big bubble two thirds empty while the
        // Korean lettering inside it was small. Keep every stage and keep the largest
        // layout that verifies; the slider sets the ceiling through sizeCap instead.
        var best: Placed? = null
        var largest = box
        for ((growW, growH) in GROWTH_STAGES) {
            val rect = grown(box, limits, growW, growH)
            largest = rect
            val fit = fitIn(text, rect, pad, paint, scale, fillColor, MIN_TEXT_SIZE) ?: continue
            val current = best
            if (current == null || fit.size > current.size) best = fit
        }
        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE)''')

rep(RENDERER,
    '        val sizeCap = max(MAX_TEXT_SIZE, box.width() * 0.22f)',
    '        // r73: the slider scales the ceiling too, so 100 can go well past the old cap\n'
    '        // while 40 keeps today\'s look at the top of the range.\n'
    '        val sizeCap = max(MAX_TEXT_SIZE, box.width() * 0.22f) * scale')

# --- 3. growth stages that can reach the bubble -----------------------------
rep(RENDERER,
    '    private val GROWTH_STAGES = listOf(\n'
    '        0f to 0f, 0.14f to 0.22f, 0.28f to 0.45f, 0.45f to 0.7f,\n'
    '    )',
    '    // r73: the stages now reach the bubble. bubbleLimit() is what stops them:\n'
    '    // the box only grows while the pixels there are still the bubble\'s own colour.\n'
    '    private val GROWTH_STAGES = listOf(\n'
    '        0f to 0f, 0.2f to 0.3f, 0.45f to 0.65f, 0.75f to 1.0f, 1.0f to 1.35f,\n'
    '    )')

# --- 4. layoutBlock needs the page to read the bubble colour ---------------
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

# --- 5. the scan itself ----------------------------------------------------
rep(RENDERER,
    '    /**\n'
    '     * How far [box] may grow: the page, and never into a neighbour. A',
    '''    /**
     * How far the box may grow before it leaves its own bubble: walk outward from each
     * edge in small steps while the pixels along that edge still match the bubble colour
     * (the fill sampled for this block), and never past [limits]. Capped at 2.2x the box
     * in each direction so a dark page cannot hand a block half the artwork.
     */
    private fun bubbleLimit(source: Bitmap, box: RectF, fillColor: Int, limits: RectF): RectF {
        if (box.width() < 4f || box.height() < 4f) return limits
        val step = max(2f, min(box.width(), box.height()) * 0.08f)
        val capX = min(limits.width(), box.width() * 2.2f)
        val capY = min(limits.height(), box.height() * 2.2f)
        var left = box.left
        var right = box.right
        var top = box.top
        var bottom = box.bottom
        while (right - left + step <= capX && right + step <= limits.right &&
            edgeIsBubble(source, fillColor, right + step, top, bottom, vertical = true)
        ) {
            right += step
        }
        while (right - left + step <= capX && left - step >= limits.left &&
            edgeIsBubble(source, fillColor, left - step, top, bottom, vertical = true)
        ) {
            left -= step
        }
        while (bottom - top + step <= capY && bottom + step <= limits.bottom &&
            edgeIsBubble(source, fillColor, left, right, bottom + step, vertical = false)
        ) {
            bottom += step
        }
        while (bottom - top + step <= capY && top - step >= limits.top &&
            edgeIsBubble(source, fillColor, left, right, top - step, vertical = false)
        ) {
            top -= step
        }
        return RectF(
            min(left, box.left), min(top, box.top),
            max(right, box.right), max(bottom, box.bottom),
        )
    }

    /** True when most of the sampled pixels along one edge line are the bubble colour. */
    private fun edgeIsBubble(
        source: Bitmap,
        fillColor: Int,
        from: Float,
        to: Float,
        fixed: Float,
        vertical: Boolean,
    ): Boolean {
        val samples = 9
        var hits = 0
        for (i in 0 until samples) {
            val t = from + (to - from) * i / (samples - 1).toFloat()
            val x = (if (vertical) fixed else t).toInt().coerceIn(0, source.width - 1)
            val y = (if (vertical) t else fixed).toInt().coerceIn(0, source.height - 1)
            val pixel = source.getPixel(x, y)
            val distance = kotlin.math.abs((pixel shr 16 and 0xFF) - (fillColor shr 16 and 0xFF)) +
                kotlin.math.abs((pixel shr 8 and 0xFF) - (fillColor shr 8 and 0xFF)) +
                kotlin.math.abs((pixel and 0xFF) - (fillColor and 0xFF))
            if (distance <= 60) hits++
        }
        return hits * 10 >= samples * 7
    }

    /**
     * How far [box] may grow: the page, and never into a neighbour. A''')

# --- 6. version ------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1360') != 1:
    die('expected versionCode 1360 from r72')
write(GRADLE, gradle.replace('\t\tversionCode = 1360', '\t\tversionCode = 1361'))

# --- post-conditions -------------------------------------------------------
text = read(RENDERER)
for token in ('bubbleLimit(source, box, fillColor', 'edgeIsBubble(', 'sizeCap = max(MAX_TEXT_SIZE, box.width() * 0.22f) * scale'):
    if token not in text:
        die('missing ' + token)
if 'val comfortable' in text:
    die('the fixed target is still there')

print('r73: text fills the bubble (bubble scan, no fixed target, slider as ceiling)')
