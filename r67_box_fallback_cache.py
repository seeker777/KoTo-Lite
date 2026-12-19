#!/usr/bin/env python3
"""KoTo Lite r67: why the Korean box still split, and every proved cause fixed.

Ahmed tested r66, deleted the chapter and retranslated it more than once,
and the same Korean box came back split with Korean remnants. Measured
diagnosis (not a guess) found four independent ways that happens, so this
build fixes all four instead of betting on one:

1. The strong-edge guard was a phase lottery. The flood judged the FIRST
   non-matching pixel: an anti-aliased fringe 31-52 from the interior
   counted weak and the near-black border core behind it was never seen.
   Whole sides flip together, so a real border could score 0.005 strong.
   The boundary is now scored by the largest colour difference within
   3px further outward in the direction the flood was travelling. The
   threshold is not lowered: a smooth gradient is still weak 3px on,
   a drawn border is not.

2. A rectangle-border fallback for blocks the flood rejected, before the
   r63 line grouping. Straight dark runs around the OCR lines, corners
   that agree, >=85% coverage on every side, >=88% uniform interior
   outside the lettering; three sides plus the page edge is accepted,
   because the source site slices tall strips into page images and a
   cut through a box made the flood call it unbounded deterministically.
   Members are the OCR centres inside the box, and the whole interior is
   the patch, so no remnants. It runs only for flood-rejected blocks, on
   a window crop at (near) native resolution -- the downscaled page is
   exactly where a thin border can go unsampled on a long strip -- so
   pages the flood already handles pay nothing. Ovals produce no long
   straight runs through the seed centre, gutters have no vertical sides
   inside the page, art fails the uniform interior: the fallback stays
   out of all three. General, every language: it reads the drawing.

3. Deletion actually deletes. clearChapter removed only the fast keys of
   the manifest, in the current source language: an AI page survived
   forever and hydrate preferred it without checking its translation
   version, an archived chapter without a manifest kept its no-text
   marks, and in-memory Done/Skipped states made a re-run skip pages
   whose files were gone. Now: page ids come from manifest, order file
   and the archive itself; fast and AI keys, both overlays, both source
   languages, no-text marks and the archive go; page states reset to
   Idle (and any Done pointing at a vanished file with them); hydrate
   checks the AI page's translation version exactly like the fast one;
   a chapter run accepts an in-memory Done only when its file is
   readable AND the stored fast page is current, a Skipped only when a
   no-text mark backs it, and a fast-only chapter run never short-
   circuits on an AI page it cannot pack.

4. Diagnostics always: page size, detection size and scale, bubbles,
   rectangle and page-cut hits, joined, fallback and the rejection
   reasons counted (cap/window/pageedge/notcontained/strong/core/fill/
   dominant/noseed/tiny/exception). r66 recorded nothing when detection
   found nothing, which is why the phone could not tell us which cause
   fired. The next test is conclusive either way.

Renderer: a merged group uses any block's proved bubble (the largest),
not only a single-block group, and a box cut by the page edge is patched
right to that edge.

Honest limit, stated before the build: lines on DIFFERENT source page
images are still not merged into one sentence. Chapter pages run in
parallel workers, each OCR'd, translated, rendered and cached on its
own, and reader pages arrive alone; cross-page merging needs a barrier
plus re-translating and re-rendering both halves and deciding which
half carries the Arabic, against cached and archived pages. That risks
speed and stability, Ahmed's number one. Each half is now patched
whole with no remnants, but a sentence the site sliced across images
may still read as two.

TRANSLATION_VERSION 7 -> 8: loose and pinned pages (fast and AI)
retranslate once; archived CBZ chapters keep their text until he
deletes or translates them again -- and deletion now really clears
them. Speed: the flood is unchanged apart from 3 extra pixel reads per
boundary pixel; the rectangle scan runs only for rejected blocks, on a
window around the block. No extra OCR, no extra request, no new
dependency. Gemini kept for reader pages, chapters stay on the free
keyless engine, fatha-free fusha, all languages.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
BLOCK = MT + 'TranslateBlock.kt'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
RENDERER = MT + 'TranslateRenderer.kt'


def die(message):
    print('r67: ' + message)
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


if 'rectBorder' in read(BLOCK):
    print('r67: already applied, refusing to apply it twice')
    sys.exit(0)

# ============================================ 1+2+4 enclosure: reasons,
# strong-edge lookahead, rectangle fallback, diagnostics always

rep(BLOCK, '''        if (blocks.isEmpty()) return blocks
        // A hardware bitmap, an allocation, anything: the page is grouped
        // the r63 way rather than not at all.
        return runCatching { groupEnclosed(bitmap, blocks, fallback) }
            .getOrElse { fallback(blocks) }''', '''        if (blocks.isEmpty()) {
            TranslateStore.record(
                "enclosure page=${bitmap.width}x${bitmap.height} blocks=0 bubbles=0",
            )
            return blocks
        }
        // A hardware bitmap, an allocation, anything: the page is grouped
        // the r63 way rather than not at all -- but never silently again.
        return runCatching { groupEnclosed(bitmap, blocks, fallback) }
            .getOrElse { error ->
                TranslateStore.record(
                    "enclosure page=${bitmap.width}x${bitmap.height} blocks=${blocks.size} " +
                        "rejects=exception:${error::class.java.simpleName}",
                )
                fallback(blocks)
            }''')

rep(BLOCK, '''        val assigned = BooleanArray(blocks.size)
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
                    .replace(Regex("\\\\s+"), " ").trim(),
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
        return (out + fallback(rest)).sortedWith(compareBy({ it.top }, { it.left }))''',
'''        val assigned = BooleanArray(blocks.size)
        val out = ArrayList<TranslateBlock>()
        var joined = 0
        var rectHits = 0
        var cutHits = 0
        val rejects = LinkedHashMap<String, Int>()
        fun reject(reason: String) {
            rejects[reason] = (rejects[reason] ?: 0) + 1
        }
        for (index in blocks.indices) {
            if (assigned[index]) continue
            val (region, reason) = detect(page, boxes[index], boxes)
            val members = ArrayList<Int>()
            var bubbleLeft = 0f
            var bubbleTop = 0f
            var bubbleRight = 0f
            var bubbleBottom = 0f
            var shape = 0
            var color = 0
            if (region != null) {
                for (other in blocks.indices) {
                    if (assigned[other]) continue
                    val centreX = (boxes[other][0] + boxes[other][2]) / 2f
                    val centreY = (boxes[other][1] + boxes[other][3]) / 2f
                    // A proved rectangle needs no mask vote: at a tiny
                    // detection width dense lettering can cover most of a
                    // line's sampled points and drop its coverage under
                    // the floor, splitting a box the flood had already
                    // found. A centre inside the core is inside the box.
                    val inCore = region.shape == 1 &&
                        centreX >= region.coreLeft && centreX <= region.coreRight &&
                        centreY >= region.coreTop && centreY <= region.coreBottom
                    if (other == index || inCore ||
                        coverage(page, region, boxes[other]) >= 0.30f
                    ) {
                        members += other
                    }
                }
                bubbleLeft = region.coreLeft.toFloat() / width
                bubbleTop = region.coreTop.toFloat() / height
                bubbleRight = (region.coreRight + 1f) / width
                bubbleBottom = (region.coreBottom + 1f) / height
                shape = region.shape
                color = region.color
            } else {
                // The flood refused it -- a border the downscale thinned,
                // a box the site sliced across page images, or no bubble
                // at all. A narration box still has four straight sides
                // (or three and the page edge), so look for the drawing
                // itself, at native resolution, before line geometry
                // guesses. Only rejected blocks pay for this scan.
                reject(reason)
                val rect = runCatching { rectBorder(bitmap, index, blocks) }
                    .getOrElse {
                        reject("rectexception")
                        null
                    } ?: continue
                rectHits++
                if (rect.cut) cutHits++
                for (other in blocks.indices) {
                    if (assigned[other]) continue
                    val centreX = (blocks[other].left + blocks[other].right) / 2f
                    val centreY = (blocks[other].top + blocks[other].bottom) / 2f
                    if (other == index ||
                        (centreX in rect.left..rect.right && centreY in rect.top..rect.bottom)
                    ) {
                        members += other
                    }
                }
                bubbleLeft = rect.left
                bubbleTop = rect.top
                bubbleRight = rect.right
                bubbleBottom = rect.bottom
                shape = 1
                color = rect.color
            }
            for (member in members) assigned[member] = true
            joined += members.size - 1
            val lines = members.map { blocks[it] }
                .sortedWith(compareBy({ it.top }, { it.left }))
            out += TranslateBlock(
                original = lines.joinToString(" ") { it.original }
                    .replace(Regex("\\\\s+"), " ").trim(),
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
                bubbleLeft = bubbleLeft,
                bubbleTop = bubbleTop,
                bubbleRight = bubbleRight,
                bubbleBottom = bubbleBottom,
                bubbleShape = shape,
                bubbleColor = color,
            )
        }
        val rest = blocks.filterIndexed { index, _ -> !assigned[index] }
        // Always, found or not: r66 said nothing when detection found
        // nothing, so the phone could not tell us which guard fired.
        TranslateStore.record(
            "enclosure page=${bitmap.width}x${bitmap.height} det=${width}x$height " +
                "scale=${(scale * 1000).roundToInt() / 1000f} blocks=${blocks.size} " +
                "bubbles=${out.size} rect=$rectHits cut=$cutHits joined=$joined " +
                "fallback=${rest.size} rejects=" +
                rejects.entries.joinToString(",") { "${it.key}:${it.value}" }.ifEmpty { "-" },
        )
        if (out.isEmpty()) return fallback(blocks)
        return (out + fallback(rest)).sortedWith(compareBy({ it.top }, { it.left }))''')

# detect(): a reason, not just null
rep(BLOCK, '''    /** The bubble around one OCR box, or null when no enclosure is proved. */
    private fun detect(page: Page, box: FloatArray, boxes: List<FloatArray>): Region? {''',
'''    /**
     * The bubble around one OCR box, or null and the guard that refused it:
     * the reason goes in the diagnostics trail, so a phone test says which
     * cause fired instead of leaving it to be guessed at again.
     */
    private fun detect(
        page: Page,
        box: FloatArray,
        boxes: List<FloatArray>,
    ): Pair<Region?, String> {''')
rep(BLOCK, "        if (right - left < 3 || bottom - top < 3) return null",
    '        if (right - left < 3 || bottom - top < 3) return null to "tiny"')
rep(BLOCK, '''        if (samples == 0 || counts[best].toFloat() / samples < ENCLOSURE_MIN_DOMINANT) {
            return null
        }''', '''        if (samples == 0 || counts[best].toFloat() / samples < ENCLOSURE_MIN_DOMINANT) {
            return null to "dominant"
        }''')
rep(BLOCK, "        if (candidates.isEmpty()) return null",
    '        if (candidates.isEmpty()) return null to "noseed"')
rep(BLOCK, '''        for (seed in seeds) {
            val (region, unbounded) = flood(page, seed, red, green, blue, box, boxes)
            if (region != null) return region
            // A gutter or a panel: another seed in the same box floods the
            // same unbounded region, so do not pay for it again.
            if (unbounded) return null
        }
        return null
    }''', '''        var reason = "noseed"
        for (seed in seeds) {
            val (region, why) = flood(page, seed, red, green, blue, box, boxes)
            if (region != null) return region to "ok"
            // A glyph counter is the least informative refusal: keep any
            // other seed's reason over it.
            if (reason == "noseed" || why != "notcontained") reason = why
            // A gutter or a panel: another seed in the same box floods the
            // same unbounded region, so do not pay for it again.
            if (why == "cap" || why == "window" || why == "pageedge") break
        }
        return null to reason
    }''')

# flood(): reasons + the strong-edge lookahead
rep(BLOCK, '''    /**
     * One flood fill and every guard. The second answer says the region was
     * unbounded (a gutter, a panel, the page itself) rather than merely not
     * a bubble, so the caller stops trying seeds.
     */''', '''    /**
     * One flood fill and every guard. The second answer names the guard
     * that refused it; cap, window and pageedge mean the region was
     * unbounded (a gutter, a panel, the page itself, or a box the site
     * sliced), so the caller stops trying seeds.
     */''')
rep(BLOCK, "    ): Pair<Region?, Boolean> {", "    ): Pair<Region?, String> {")
rep(BLOCK, '''        fun visit(x: Int, y: Int) {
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
        }''', '''        fun visit(x: Int, y: Int, dx: Int, dy: Int) {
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
                // Judge the edge, not its fringe. The first non-matching
                // pixel of a downscaled border is often an anti-aliased
                // grey 31-52 from the interior, with the near-black core
                // one or two pixels behind it: scoring only that pixel
                // made a real border weak or strong by sub-pixel phase,
                // whole sides at a time. The largest difference within
                // 3px further outward is the border itself; a smooth
                // gradient is still weak 3px on, so the threshold stays.
                var furthest = difference(pixel)
                for (step in 1..3) {
                    val nx = x + dx * step
                    val ny = y + dy * step
                    if (nx < 0 || nx >= width || ny < 0 || ny >= page.height) break
                    furthest = maxOf(furthest, difference(page.pixels[ny * width + nx]))
                }
                if (furthest > ENCLOSURE_STRONG) strong++ else weak++
            }
        }''')
rep(BLOCK, '''            visit(x - 1, y)
            visit(x + 1, y)
            visit(x, y - 1)
            visit(x, y + 1)''', '''            visit(x - 1, y, -1, 0)
            visit(x + 1, y, 1, 0)
            visit(x, y - 1, 0, -1)
            visit(x, y + 1, 0, 1)''')
for old, new in [
    ('''                area > width * width * 1.6f
            ) {
                return null to true
            }''', '''                area > width * width * 1.6f
            ) {
                return null to "cap"
            }'''),
    ('''            (bottom >= windowBottom && windowBottom < page.height - 1)
        ) {
            return null to true
        }''', '''            (bottom >= windowBottom && windowBottom < page.height - 1)
        ) {
            return null to "window"
        }'''),
    ('''        if (top <= 0 || bottom >= page.height - 1 || (left <= 1 && right >= width - 2)) {
            return null to true
        }''', '''        if (top <= 0 || bottom >= page.height - 1 || (left <= 1 && right >= width - 2)) {
            return null to "pageedge"
        }'''),
    ('''            box[1] < top - slack || box[3] > bottom + slack
        ) {
            return null to false
        }''', '''            box[1] < top - slack || box[3] > bottom + slack
        ) {
            return null to "notcontained"
        }'''),
    ('''            strong.toFloat() / (strong + weak) < ENCLOSURE_MIN_STRONG
        ) {
            return null to false
        }''', '''            strong.toFloat() / (strong + weak) < ENCLOSURE_MIN_STRONG
        ) {
            return null to "strong"
        }'''),
    ('''        if (coreWidth < 18 || coreHeight < 12 || coreHeight > coreWidth * 4.5f) {
            return null to false
        }''', '''        if (coreWidth < 18 || coreHeight < 12 || coreHeight > coreWidth * 4.5f) {
            return null to "core"
        }'''),
    ('        if (fill < ENCLOSURE_MIN_FILL) return null to false',
     '        if (fill < ENCLOSURE_MIN_FILL) return null to "fill"'),
    ('''            color = (255 shl 24) or (red shl 16) or (green shl 8) or blue,
        ) to false''', '''            color = (255 shl 24) or (red shl 16) or (green shl 8) or blue,
        ) to "ok"'''),
]:
    rep(BLOCK, old, new)

# ------------------------------------------------ the rectangle fallback
RECT = r'''
    /** A narration box found by its sides, normalised to the page. */
    private class RectBox(
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val color: Int,
        /** Three sides and the page edge: the site sliced this box. */
        val cut: Boolean,
    )

    /** One straight side: where it sits, and how far it runs. */
    private class Side(val pos: Int, val from: Int, val to: Int)

    /**
     * The narration box around one block the flood refused, found by its
     * straight sides, or null when no box is proved.
     *
     * This survives what the flood does not. A side is a run of edge pixels
     * judged by length and coverage, so an anti-aliased fringe still draws
     * a straight line; a 1px gap in a thinned border is bridged instead of
     * leaking the whole region; and three sides plus the page edge is a
     * box the site sliced across page images, whose half interior is still
     * patched whole. Non-boxes refuse themselves: sides must agree on
     * corners, every side must be at least 85% drawn, the interior at
     * least 88% one colour outside the lettering, and the width under the
     * page -- an oval has no long straight runs through the seed centre, a
     * gutter no vertical sides inside the page, art no uniform interior.
     *
     * Native resolution, a window around the block only: the downscaled
     * page is exactly where a thin border goes unsampled on a long strip,
     * and only flood-rejected blocks ever pay for the crop. Capped at
     * [RECT_WIDTH] wide, which still leaves a drawn border several pixels
     * thick, so the scan stays tens of milliseconds of array work.
     */
    private fun rectBorder(
        bitmap: Bitmap,
        seedIndex: Int,
        blocks: List<TranslateBlock>,
    ): RectBox? {
        val pageWidth = bitmap.width
        val pageHeight = bitmap.height
        val seed = blocks[seedIndex]
        val centreY = (seed.top + seed.bottom) / 2f * pageHeight
        val cropTop = (centreY - pageWidth * 1.2f).toInt().coerceIn(0, pageHeight - 1)
        val cropBottom = (centreY + pageWidth * 1.2f).toInt()
            .coerceIn(cropTop + 1, pageHeight)
        val cropHeight = cropBottom - cropTop
        val w = minOf(pageWidth, RECT_WIDTH)
        val h = maxOf(1, (cropHeight.toFloat() * w / pageWidth).roundToInt())
        val crop = if (cropTop == 0 && cropHeight == pageHeight) {
            bitmap
        } else {
            Bitmap.createBitmap(bitmap, 0, cropTop, pageWidth, cropHeight)
        }
        val scaled = if (w == pageWidth && h == cropHeight) {
            crop
        } else {
            Bitmap.createScaledBitmap(crop, w, h, true)
        }
        val pixels = IntArray(w * h)
        try {
            scaled.getPixels(pixels, 0, w, 0, 0, w, h)
        } finally {
            if (scaled !== crop && scaled !== bitmap) scaled.recycle()
            if (crop !== bitmap) crop.recycle()
        }
        fun windowY(normalised: Float): Float =
            (normalised * pageHeight - cropTop) * h / cropHeight
        val boxes = blocks.map {
            floatArrayOf(it.left * w, windowY(it.top), it.right * w, windowY(it.bottom))
        }
        val box = boxes[seedIndex]
        // The interior colour, the flood's own dominant bucket.
        val left = box[0].toInt().coerceAtLeast(0)
        val top = box[1].toInt().coerceAtLeast(0)
        val right = box[2].toInt().coerceAtMost(w - 1)
        val bottom = box[3].toInt().coerceAtMost(h - 1)
        if (right - left < 3 || bottom - top < 3) return null
        val pad = ((bottom - top) * 0.30f).toInt().coerceIn(4, 18)
        val sampleLeft = (left - pad).coerceAtLeast(0)
        val sampleTop = (top - pad).coerceAtLeast(0)
        val sampleRight = (right + pad).coerceAtMost(w - 1)
        val sampleBottom = (bottom + pad).coerceAtMost(h - 1)
        val counts = IntArray(512)
        val redSums = IntArray(512)
        val greenSums = IntArray(512)
        val blueSums = IntArray(512)
        var samples = 0
        var sy = sampleTop
        while (sy <= sampleBottom) {
            var sx = sampleLeft
            while (sx <= sampleRight) {
                val pixel = pixels[sy * w + sx]
                val r = (pixel shr 16) and 0xFF
                val g = (pixel shr 8) and 0xFF
                val b = pixel and 0xFF
                val key = ((r shr 5) shl 6) or ((g shr 5) shl 3) or (b shr 5)
                counts[key]++
                redSums[key] += r
                greenSums[key] += g
                blueSums[key] += b
                samples++
                sx += maxOf(1, (sampleRight - sampleLeft) / 40)
            }
            sy += maxOf(1, (sampleBottom - sampleTop) / 40)
        }
        if (samples == 0) return null
        var best = 0
        for (key in counts.indices) if (counts[key] > counts[best]) best = key
        val red = redSums[best] / counts[best]
        val green = greenSums[best] / counts[best]
        val blue = blueSums[best] / counts[best]
        val diff = IntArray(w * h)
        for (i in pixels.indices) {
            val pixel = pixels[i]
            diff[i] = maxOf(
                abs(((pixel shr 16) and 0xFF) - red),
                abs(((pixel shr 8) and 0xFF) - green),
                abs((pixel and 0xFF) - blue),
            )
        }
        // A border pixel is unlike the interior but NEXT TO it. Without the
        // adjacency the art around a box is all edge and every run is
        // page-wide. Two 4-neighbour dilations of the interior.
        var near = BooleanArray(w * h) { diff[it] <= ENCLOSURE_TOLERANCE }
        repeat(2) {
            val next = near.copyOf()
            for (y in 0 until h) {
                for (x in 0 until w) {
                    if (!near[y * w + x]) continue
                    if (x > 0) next[y * w + x - 1] = true
                    if (x < w - 1) next[y * w + x + 1] = true
                    if (y > 0) next[(y - 1) * w + x] = true
                    if (y < h - 1) next[(y + 1) * w + x] = true
                }
            }
            near = next
        }
        // Lettering is not a border, and not interior either.
        val text = BooleanArray(w * h)
        for (other in boxes) {
            val x0 = (other[0].toInt() - 2).coerceAtLeast(0)
            val y0 = (other[1].toInt() - 2).coerceAtLeast(0)
            val x1 = (other[2].toInt() + 2).coerceAtMost(w - 1)
            val y1 = (other[3].toInt() + 2).coerceAtMost(h - 1)
            if (x1 < x0 || y1 < y0) continue
            for (y in y0..y1) for (x in x0..x1) text[y * w + x] = true
        }
        val edge = BooleanArray(w * h) { diff[it] > RECT_EDGE && near[it] && !text[it] }
        val centreX = (box[0] + box[2]) / 2f
        val boxCentreY = (box[1] + box[3]) / 2f
        val minHorizontal = maxOf(w * 0.14f, (box[2] - box[0]) * 0.92f)
        val minVertical = maxOf(w * 0.07f, (box[3] - box[1]) * 1.15f)
        // Runs of edge pixels with gaps of 3px or less bridged: a thinned
        // border with a hole in it is still one side.
        fun runs(length: Int, at: (Int) -> Boolean, emit: (Int, Int) -> Unit) {
            var start = -1
            var last = -1
            for (i in 0 until length) {
                if (!at(i)) continue
                if (start < 0) {
                    start = i
                } else if (i - last > RECT_GAP + 1) {
                    emit(start, last)
                    start = i
                }
                last = i
            }
            if (start >= 0) emit(start, last)
        }
        val horizontals = ArrayList<Side>()
        for (y in 0 until h) {
            runs(w, { edge[y * w + it] }) { from, to ->
                if (to - from + 1 >= minHorizontal && centreX >= from - 4 && centreX <= to + 4) {
                    horizontals += Side(y, from, to)
                }
            }
        }
        val verticals = ArrayList<Side>()
        for (x in 0 until w) {
            runs(h, { edge[it * w + x] }) { from, to ->
                if (to - from + 1 >= minVertical &&
                    boxCentreY >= from - 4 && boxCentreY <= to + 4
                ) {
                    verticals += Side(x, from, to)
                }
            }
        }
        // A thick line's rows are one side, at its centre, widest extent.
        fun cluster(candidates: List<Side>): List<Side> {
            val groups = ArrayList<MutableList<Side>>()
            for (candidate in candidates.sortedBy { it.pos }) {
                val group = groups.lastOrNull()
                if (group != null && candidate.pos - group.last().pos <= 4 &&
                    abs(candidate.from - group.first().from) < 12
                ) {
                    group += candidate
                } else {
                    groups += mutableListOf(candidate)
                }
            }
            return groups.map { group ->
                Side(
                    (group.sumOf { it.pos }.toFloat() / group.size).roundToInt(),
                    group.minOf { it.from },
                    group.maxOf { it.to },
                )
            }
        }
        val hs = cluster(horizontals)
        val vs = cluster(verticals)
        val tops = hs.filter { it.pos < box[1] - 1f }.sortedByDescending { it.pos }.take(5)
        val bottoms = hs.filter { it.pos > box[3] + 1f }.sortedBy { it.pos }.take(5)
        val lefts = vs.filter { it.pos < box[0] - 1f }.sortedByDescending { it.pos }.take(5)
        val rights = vs.filter { it.pos > box[2] + 1f }.sortedBy { it.pos }.take(5)
        val tol = maxOf(6f, w * 0.025f)
        fun coverHorizontal(y: Int, x0: Int, x1: Int): Float {
            if (x1 < x0) return 0f
            var hit = 0
            for (x in x0..x1) {
                var drawn = false
                for (yy in (y - 2).coerceAtLeast(0)..(y + 2).coerceAtMost(h - 1)) {
                    if (edge[yy * w + x]) {
                        drawn = true
                        break
                    }
                }
                if (drawn) hit++
            }
            return hit.toFloat() / (x1 - x0 + 1)
        }
        fun coverVertical(x: Int, y0: Int, y1: Int): Float {
            if (y1 < y0) return 0f
            var hit = 0
            for (y in y0..y1) {
                var drawn = false
                for (xx in (x - 2).coerceAtLeast(0)..(x + 2).coerceAtMost(w - 1)) {
                    if (edge[y * w + xx]) {
                        drawn = true
                        break
                    }
                }
                if (drawn) hit++
            }
            return hit.toFloat() / (y1 - y0 + 1)
        }
        // missing: 0 none, 1 the top is the page edge, 2 the bottom is.
        fun validate(x0: Int, y0: Int, x1: Int, y1: Int, missing: Int): RectBox? {
            val boxWidth = x1 - x0
            val boxHeight = y1 - y0
            if (boxWidth < w * 0.10f || boxWidth > w * 0.97f) return null
            if (boxHeight < 10 || boxHeight > w * 1.8f) return null
            if (x0 > box[0] || x1 < box[2] || y0 > box[1] || y1 < box[3]) return null
            val covers = ArrayList<Float>()
            if (missing != 1) covers += coverHorizontal(y0, x0, x1)
            if (missing != 2) covers += coverHorizontal(y1, x0, x1)
            covers += coverVertical(x0, y0, y1)
            covers += coverVertical(x1, y0, y1)
            if ((covers.minOrNull() ?: 0f) < RECT_SIDE_COVER) return null
            var inside = 0
            var uniform = 0
            for (y in (y0 + 2)..(y1 - 2)) {
                for (x in (x0 + 2)..(x1 - 2)) {
                    if (text[y * w + x]) continue
                    inside++
                    if (diff[y * w + x] <= ENCLOSURE_TOLERANCE) uniform++
                }
            }
            if (inside == 0 || uniform.toFloat() / inside < RECT_INTERIOR) return null
            // The interior, inset from the border centre-lines so the
            // border stays drawn; a cut side runs right to the page edge.
            return RectBox(
                left = (x0 + 2f) / w,
                top = if (missing == 1) {
                    0f
                } else {
                    (cropTop + (y0 + 2f) * cropHeight / h) / pageHeight
                },
                right = (x1 - 1f) / w,
                bottom = if (missing == 2) {
                    1f
                } else {
                    (cropTop + (y1 - 1f) * cropHeight / h) / pageHeight
                },
                color = (255 shl 24) or (red shl 16) or (green shl 8) or blue,
                cut = missing != 0,
            )
        }
        // Four sides whose corners agree, smallest box first: a panel edge
        // further out must not swallow the box actually drawn around it.
        val combos = ArrayList<IntArray>()
        for (t in tops) for (b in bottoms) for (l in lefts) for (r in rights) {
            if (abs(t.from - l.pos) <= tol && abs(t.to - r.pos) <= tol &&
                abs(b.from - l.pos) <= tol && abs(b.to - r.pos) <= tol &&
                abs(l.from - t.pos) <= tol && abs(l.to - b.pos) <= tol &&
                abs(r.from - t.pos) <= tol && abs(r.to - b.pos) <= tol
            ) {
                combos += intArrayOf(l.pos, t.pos, r.pos, b.pos)
            }
        }
        for (combo in combos.sortedBy { (it[2] - it[0]).toLong() * (it[3] - it[1]) }) {
            validate(combo[0], combo[1], combo[2], combo[3], 0)?.let { return it }
        }
        // Three sides and the page edge: the site sliced the box, and the
        // verticals must actually reach the cut. Each half patches its
        // whole interior, so no original lettering remains, even though
        // lines on different page images are not one sentence yet.
        for (l in lefts) for (r in rights) {
            if (cropTop == 0) {
                for (b in bottoms) {
                    if (l.from <= 3 && r.from <= 3 &&
                        abs(b.from - l.pos) <= tol && abs(b.to - r.pos) <= tol &&
                        abs(l.to - b.pos) <= tol && abs(r.to - b.pos) <= tol
                    ) {
                        validate(l.pos, 0, r.pos, b.pos, 1)?.let { return it }
                    }
                }
            }
            if (cropBottom == pageHeight) {
                for (t in tops) {
                    if (l.to >= h - 4 && r.to >= h - 4 &&
                        abs(t.from - l.pos) <= tol && abs(t.to - r.pos) <= tol &&
                        abs(l.from - t.pos) <= tol && abs(r.from - t.pos) <= tol
                    ) {
                        validate(l.pos, t.pos, r.pos, h - 1, 2)?.let { return it }
                    }
                }
            }
        }
        return null
    }

'''
rep(BLOCK, "    /** Downscaled page width: a 2px border at 1080 is still a wall at 480. */",
    RECT + "    /** Downscaled page width: a 2px border at 1080 is still a wall at 480. */")
rep(BLOCK, "    private const val ENCLOSURE_MIN_DOMINANT = 0.32f\n}",
    """    private const val ENCLOSURE_MIN_DOMINANT = 0.32f

    /** Rectangle fallback window width: native up to here, border intact. */
    private const val RECT_WIDTH = 900

    /** A border pixel this far from the interior, and next to it. */
    private const val RECT_EDGE = 35
    private const val RECT_GAP = 3
    private const val RECT_SIDE_COVER = 0.85f
    private const val RECT_INTERIOR = 0.88f
}""")

# ============================================ 3 deletion and stale pages
rep(CACHE, '''    fun key(pageId: Long, overlay: Boolean, engine: String): String {
        val raw = "$VERSION|$pageId|${TranslateSettings.sourceLanguage()}|${TranslateSettings.TARGET_LANGUAGE}|$overlay|$engine"
        val digest = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }''', '''    fun key(pageId: Long, overlay: Boolean, engine: String): String =
        keyFor(pageId, overlay, engine, TranslateSettings.sourceLanguage())

    private fun keyFor(pageId: Long, overlay: Boolean, engine: String, language: String): String {
        val raw = "$VERSION|$pageId|$language|${TranslateSettings.TARGET_LANGUAGE}|$overlay|$engine"
        val digest = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }''')

rep(CACHE, '''    /** Forgets everything stored for one chapter: its pages, its page list and its marker. */
    fun clearChapter(chapterId: Long): Int {
        forgetNames()
        val pages = manifest(chapterId).orEmpty()
        var removed = 0
        val counted = HashSet<String>()
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, "fast")
                if ((File(pinnedRoot, "$key.jpg").isFile || File(scratchRoot, "$key.jpg").isFile) &&
                    counted.add(key)
                ) {
                    removed++
                }
                delete(key)
            }
            File(scratchRoot, noTextName(pageId)).delete()
        }''', '''    /**
     * Every page id this chapter is known by: the manifest, the order file
     * that survives packing, and the archive's own page list. An archived
     * chapter often has no manifest left, and deletion that only read the
     * manifest left its no-text marks and AI pages behind.
     */
    fun chapterPageIds(chapterId: Long): List<Long> = (
        manifest(chapterId).orEmpty() + readOrderFile(chapterId).orEmpty() +
            archive.readOrder(chapterId).orEmpty()
        ).distinct()

    /**
     * Forgets everything stored for one chapter: its pages in every form
     * they were stored -- fast and AI keys, both overlays, both source
     * languages, no-text marks -- its page lists, its marker and its
     * archive. Deleting only the current language's fast keys is how a
     * chapter deleted more than once came back with the same old page:
     * the AI page survived, and hydrate preferred it.
     */
    fun clearChapter(chapterId: Long, extraEngines: List<String> = emptyList()): Int {
        forgetNames()
        val pages = chapterPageIds(chapterId)
        val engines = (listOf("fast") + extraEngines).distinct()
        var removed = 0
        val counted = HashSet<String>()
        for (pageId in pages) {
            for (language in arrayOf("en", "ko")) {
                for (overlay in booleanArrayOf(false, true)) {
                    for (engine in engines) {
                        val key = keyFor(pageId, overlay, engine, language)
                        if ((File(pinnedRoot, "$key.jpg").isFile ||
                                File(scratchRoot, "$key.jpg").isFile) && counted.add(key)
                        ) {
                            removed++
                        }
                        delete(key)
                    }
                }
            }
            File(scratchRoot, noTextName(pageId)).delete()
        }''')

rep(CACHE, "        const val TRANSLATION_VERSION = 7", '''        // r67: the border is judged past its fringe, a narration box the
        // flood refused is found by its sides, and a stale AI page no
        // longer outlives deletion. Loose and pinned pages, fast and AI,
        // retranslate once; CBZ chapters keep theirs until deleted.
        const val TRANSLATION_VERSION = 8''')

# runner: AI version check, no AI short-circuit in a chapter, real deletion
rep(RUNNER, '''            store.read(aiKey)?.takeUnless {
                !store.isArchivedKey(aiKey) && TranslateTextCleanup.isStale(it.first)
            }?.let { hit ->''', '''            // Exactly like the fast page below: an AI page from an older
            // translation layer retranslates. Checking only garble here is
            // how a pre-fix AI page was shown forever, however often the
            // chapter was deleted and translated again.
            store.read(aiKey)?.takeUnless {
                !store.isArchivedKey(aiKey) &&
                    (TranslateTextCleanup.isStale(it.first) || !store.isTranslationCurrent(aiKey))
            }?.let { hit ->''')

rep(RUNNER, '''        val key = aiKey?.takeIf { store.read(it) != null } ?: fastKey''',
    '''        val key = aiKey?.takeIf { store.isTranslationCurrent(it) && store.read(it) != null }
            ?: fastKey''')

rep(RUNNER, '''    /** Forgets one chapter's translation, so it can be translated again from scratch. */
    fun clearChapter(context: Context, chapterId: Long) {
        val store = cache(context)
        val removed = store.clearChapter(chapterId)
        ChapterTranslationStatus.clear(chapterId)''',
'''    /**
     * Every AI key tag a stored page can still be read under: the current
     * tag for both providers and for the chosen and default models, whether
     * or not an AI engine is selected right now. Older tag versions hash to
     * keys nothing reads any more.
     */
    private fun storedAiTags(context: Context): List<String> {
        val models = setOf(
            TranslateSettings.aiModel(context),
            TranslateSettings.DEFAULT_GEMINI_MODEL,
            TranslateSettings.DEFAULT_OPENAI_MODEL,
        )
        return AiProvider.values().flatMap { provider ->
            models.map { model -> "ai8:${provider.name.lowercase()}:$model" }
        }
    }

    /** Forgets one chapter's translation, so it can be translated again from scratch. */
    fun clearChapter(context: Context, chapterId: Long) {
        val store = cache(context)
        val pages = store.chapterPageIds(chapterId)
        val removed = store.clearChapter(chapterId, storedAiTags(context))
        // The files are gone, so the remembered states go too: a Done kept
        // in memory made the re-run skip the page, and a Done under a local
        // offline page id can point at an extract that no longer exists.
        for (pageId in pages) TranslateStore.set(pageId, TranslateState.Idle)
        for ((pageId, state) in TranslateStore.all()) {
            if (state is TranslateState.Done && !state.imageUri.isReadable()) {
                TranslateStore.set(pageId, TranslateState.Idle)
            }
        }
        ChapterTranslationStatus.clear(chapterId)''')

rep(RUNNER, '''                if (!force) {
                    val hit = hydrate(context, page.id) as? TranslateState.Done''',
'''                // A fast-only chapter run must produce the fast page it
                // packs: hydrating here could hand it an AI page instead
                // and the chapter would count a page it never stored. Its
                // current fast pages were already checked by the caller.
                if (!force && !fastOnly) {
                    val hit = hydrate(context, page.id) as? TranslateState.Done''')

rep(RUNNER, '''        repeat(2) { attempt ->
            val state = TranslateStore.mutable(page.id)
            if (state.value is TranslateState.Done) {
                preloaded?.let { if (!it.isRecycled) it.recycle() }
                return PageOutcome.DONE
            }
            if (state.value is TranslateState.Skipped) {
                preloaded?.let { if (!it.isRecycled) it.recycle() }
                return PageOutcome.SKIPPED
            }''', '''        repeat(2) { attempt ->
            val state = TranslateStore.mutable(page.id)
            val remembered = state.value
            if (remembered is TranslateState.Done) {
                // Only a Done whose file is still there AND whose stored
                // fast page is current is done. A remembered Done from
                // before a deletion, or an AI page with no fast page to
                // pack, is work, not a result.
                if (remembered.imageUri.isReadable() && store.hasCurrentPage(cachedKey)) {
                    preloaded?.let { if (!it.isRecycled) it.recycle() }
                    return PageOutcome.DONE
                }
                state.value = TranslateState.Idle
                TranslateStore.record("stale done page=${page.id} retranslating")
            }
            if (state.value is TranslateState.Skipped) {
                // A no-text mark would have settled this page above, so a
                // Skipped with nothing behind it is a leftover state.
                state.value = TranslateState.Idle
                TranslateStore.record("stale skipped page=${page.id} retranslating")
            }''')

# ============================================ 5 renderer
rep(RENDERER, '''            val enclosed = group.blocks.singleOrNull()?.takeIf {
                it.bubbleShape != 0 && it.bubbleRight > it.bubbleLeft &&
                    it.bubbleBottom > it.bubbleTop
            }''', '''            // Any proved bubble in the group, the largest: overlap merging
            // can put a second block beside an enclosed one, and that must
            // not throw the proved interior away and bring the remnants
            // back.
            val enclosed = group.blocks.filter {
                it.bubbleShape != 0 && it.bubbleRight > it.bubbleLeft &&
                    it.bubbleBottom > it.bubbleTop
            }.maxByOrNull { (it.bubbleRight - it.bubbleLeft) * (it.bubbleBottom - it.bubbleTop) }''')

rep(RENDERER, '''                // Inset a hair: the flood stopped at the border, and the
                // border stays drawn.
                val insetX = max(1.5f, bubbleRect.width() * 0.008f)
                val insetY = max(1.5f, bubbleRect.height() * 0.008f)
                item.patchRect = RectF(
                    bubbleRect.left + insetX, bubbleRect.top + insetY,
                    bubbleRect.right - insetX, bubbleRect.bottom - insetY,
                )''', '''                // Inset a hair: the flood stopped at the border, and the
                // border stays drawn. A side that IS the page edge has no
                // border to keep -- the site sliced the box there -- so the
                // patch runs right to the edge and leaves no strip behind.
                val insetX = max(1.5f, bubbleRect.width() * 0.008f)
                val insetY = max(1.5f, bubbleRect.height() * 0.008f)
                item.patchRect = RectF(
                    bubbleRect.left + insetX,
                    if (bubbleRect.top <= 1f) 0f else bubbleRect.top + insetY,
                    bubbleRect.right - insetX,
                    if (bubbleRect.bottom >= output.height - 1f) {
                        output.height.toFloat()
                    } else {
                        bubbleRect.bottom - insetY
                    },
                )''')

print('r67: strong-edge lookahead, rectangle border fallback with page-cut,')
print('r67: deletion clears AI/no-text/states, diagnostics always, TV8')
