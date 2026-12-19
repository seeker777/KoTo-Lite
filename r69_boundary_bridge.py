#!/usr/bin/env python3
"""KoTo Lite r69: cut bubbles read whole, missing bubbles kept, r65 look kept.

Proven root cause on Ahmed's own chapter (303 slices of 690x1600, private,
never committed): his split Korean box is cut THROUGH its first text line
by the slice boundary, 22px of the line on one page and 17px on the next,
the other lines whole below. The app reads each page alone, so no grouping
or drawing change could ever fix it -- which is why r66/r67 changed
nothing but the bubble size.

r69 adds one fail-safe chapter pass after the review and before packing.
Only boundaries that may have hurt a bubble are read again, as one small
crop across the cut (a single OCR tile by construction), with the
unchanged OCR, BubbleGrouping, free translation and r65 renderer. A block
from the crop is kept ONLY when it really crosses the cut, sits whole
inside the crop, and replaces no page block that knows lines far past it;
otherwise the pages keep their own readings byte for byte. A repaired pair
is drawn stitched and sliced back at the original heights, same cache
keys, so storage, offline reading and page order are untouched, and the
bubble is the r65 bubble, whole instead of half. Triggers measured on the
exact chapter: the edge-ink test fires on 28 of 302 cuts (Ahmed's box
among them, 11 of the 13 glyph cuts the survey found), block proximity
may add more, and a false trigger costs one small OCR crop and changes
nothing.

Deliberately NOT in r69: whole-chapter stitching or reslicing (proved to
fail: tile cap, 10,452px gutter gaps), any renderer/grouping/tiling change
(the renderer stays byte-for-byte r65), and the secondary rectangle
extra-merge for small+big text in one box -- dropped to keep this version
small and safe; it can be its own version. Reader single pages are not
covered: the pass needs the chapter. Archived chapters keep their pages
until deleted and translated again. ML Kit's reading of the crop is
unproven until Ahmed's phone; the local proof used derived ink lines.

Also in r69 (Ahmed: whole bubbles left untranslated; mechanisms proven
in code, ML Kit's actual output on his pages unproven): an OCR retry
(inverted, or native-resolution for a downscaled tile) can no longer
replace a tile with fewer bubbles -- quality() is Latin-only, so a
Korean tile with one garbled Latin SFX scored near 0 and an inverted
read that had lost most bubbles but no Latin scored 1.0. A winning
retry now keeps baseline orphans, and for Korean it must keep at least
85% of the Hangul. An empty tile gets the inverted retry. One-character
lines survive when guarded (Hangul syllable, a block with other lines,
or a letter/digit at least 14px tall); punctuation-only still drops.
No-text means truly empty, keyed by translation version and language,
old marks ignored and deletion clears every form. Normal Korean is no
longer flagged bad merely because Arabic is over 3x its length (5x for
Hangul in isBadAnswer, TranslateQuality.score and acceptable), blanks
go first inside the existing review caps, and a blank answer can still
be answered by the local interjection guard. NOT done: uncapped blank
retry (a rate-limited chapter could send hundreds of fallback requests
and stall packing; blanks already retry in-page, then first in the
capped chapter review) and enclosure crop-OCR. Dedupe thresholds,
BubbleGrouping, renderer geometry, cleanSource tables and
one-q-per-bubble are untouched.

TRANSLATION_VERSION 9 -> 10 so loose pages retranslate once.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
MLKIT = MT + 'MlKitOcrEngine.kt'
ENGINE = MT + 'PageTranslationEngine.kt'
CLEANUP = MT + 'TranslateTextCleanup.kt'
MEMORY = MT + 'TranslateMemory.kt'


def die(message):
    print('r69: ' + message)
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


if 'repairCutBoundaries' in read(RUNNER):
    print('r69: already applied, refusing to apply it twice')
    sys.exit(0)

# The look guard r68 set still holds: no enclosure code, anywhere it was.
for path, symbols in (
    (MT + 'TranslateBlock.kt', ('BubbleEnclosure', 'rectBorder', 'bubbleShape')),
    (MT + 'TranslateRenderer.kt', ('bubbleShape', 'enclosed')),
    (MT + 'PageTranslationEngine.kt', ('BubbleEnclosure',)),
):
    text = read(path)
    for symbol in symbols:
        if symbol in text:
            die(f'{path}: enclosure symbol {symbol} present; r69 keeps the r65 look')

rep(CACHE, "        const val TRANSLATION_VERSION = 9", '''        // r69: a bubble cut by a page slice is read whole across the
        // cut, with the r65 renderer untouched. 10, so loose and pinned
        // pages retranslate once; an archived CBZ chapter keeps its pages
        // until it is deleted or translated again.
        const val TRANSLATION_VERSION = 10''')

rep(RUNNER, "import android.graphics.BitmapFactory\n",
    "import android.graphics.BitmapFactory\nimport android.graphics.Canvas\n")

# A page holding a bubble made whole across a cut is never redrawn alone
# for a font change: its two halves could choose different sizes.
rep(RUNNER, "        if (hit.first.isEmpty()) return@withContext\n", '''        if (hit.first.isEmpty()) return@withContext
        if (hit.first.any { it.top < 0f || it.bottom > 1f }) return@withContext
''')

rep(RUNNER, "            applyChapterReview(context, loader, pages, chapterSession, overlayFlag)\n",
    '''            applyChapterReview(context, loader, pages, chapterSession, overlayFlag)
            // Bubbles the slice cut in two, made whole before packing.
            // Fail-safe inside: a boundary that cannot be repaired keeps
            // its pages, and nothing here may fail the chapter.
            repairCutBoundaries(
                context, loader, pages, chapterSession, overlayFlag,
                missing.map { it.id }.toSet(),
            )
''')

BRIDGE = '''
    /**
     * r69: a webtoon chapter is one long strip cut into slices, and the cut
     * can fall through a bubble -- through its first line, on Ahmed's
     * Korean box. Each page alone then reads half a sentence and leaves
     * the other half's lettering showing, however good the grouping is,
     * because the neighbour was never seen. This pass runs after the
     * chapter review and before packing: only boundaries a cut may have
     * hurt are read once more, as one small crop across the cut, with the
     * unchanged OCR, grouping, translation and renderer. A block from
     * that crop is kept only when it really crosses the cut, so a bubble
     * that merely sits near an edge keeps its page's own reading exactly.
     * The pair is drawn stitched and sliced back at the original heights,
     * so the bubble is the r65 bubble, whole; storage, offline reading
     * and page order never see a different page. Nothing here may fail
     * the chapter: any boundary that cannot be repaired keeps r65.
     */
    private suspend fun repairCutBoundaries(
        context: Context,
        loader: PageLoader,
        pages: List<ContentPage>,
        session: TranslateSession,
        overlay: Boolean,
        touched: Set<Long>,
    ) {
        var upper: Bitmap? = null
        var upperIndex = -1
        var triggered = 0
        var repaired = 0
        try {
            for (i in 0 until pages.size - 1) {
                if (pages[i].id !in touched && pages[i + 1].id !in touched) continue
                var lower: Bitmap? = null
                try {
                    if (upperIndex != i) {
                        upper?.let { if (!it.isRecycled) it.recycle() }
                        upper = loadBitmap(context, loader, pages[i])
                        upperIndex = i
                    }
                    lower = loadBitmap(context, loader, pages[i + 1])
                    val first = upper
                    val second = lower
                    if (first != null && second != null &&
                        !first.isRecycled && !second.isRecycled
                    ) {
                        val outcome = repairOneBoundary(
                            context, pages[i], pages[i + 1], first, second,
                            session, overlay, i,
                        )
                        if (outcome >= 1) triggered++
                        if (outcome >= 2) repaired++
                    }
                } catch (e: CancellationException) {
                    lower?.let { if (!it.isRecycled) it.recycle() }
                    throw e
                } catch (e: Throwable) {
                    TranslateStore.timing(
                        "r69 boundary=$i kept as it was: " +
                            (e.message ?: e::class.java.simpleName),
                    )
                }
                // The lower page is the next pair's upper page, read once.
                if (lower != null) {
                    upper?.let { if (!it.isRecycled && it !== lower) it.recycle() }
                    upper = lower
                    upperIndex = i + 1
                }
            }
        } finally {
            upper?.let { if (!it.isRecycled) it.recycle() }
        }
        TranslateStore.record(
            "r69 boundaries triggered=$triggered repaired=$repaired of ${pages.size - 1}",
        )
    }

    /** 0 = not triggered, 1 = read across the cut, 2 = a bubble was made whole. */
    private suspend fun repairOneBoundary(
        context: Context,
        pageA: ContentPage,
        pageB: ContentPage,
        bitmapA: Bitmap,
        bitmapB: Bitmap,
        session: TranslateSession,
        overlay: Boolean,
        index: Int,
    ): Int {
        // One strip cut in slices: same width, or the pages are not one strip.
        if (bitmapA.width != bitmapB.width) return 0
        val width = bitmapA.width
        val heightA = bitmapA.height
        val heightB = bitmapB.height
        if (width < 200 || heightA < 200 || heightB < 200) return 0
        if (width.toLong() * (heightA + heightB) > 12_000_000L) return 0
        val store = cache(context)
        val keyA = store.key(pageA.id, overlay, FAST_TAG)
        val keyB = store.key(pageB.id, overlay, FAST_TAG)
        // An archived page is Ahmed's finished chapter, never redrawn here.
        if (store.isArchivedKey(keyA) || store.isArchivedKey(keyB)) return 0
        // A page with neither blocks nor a no-text mark failed its own run:
        // writing a bridge-only page over it would hide the rest forever.
        val blocksA = store.read(keyA)?.first
            ?: if (store.hasNoText(pageA.id)) emptyList() else return 0
        val blocksB = store.read(keyB)?.first
            ?: if (store.hasNoText(pageB.id)) emptyList() else return 0
        if (!blocksNearCut(blocksA, blocksB, width, heightA, heightB) &&
            !inkAcrossCut(bitmapA, bitmapB)
        ) {
            return 0
        }

        // One crop across the cut, small enough that the page engine reads
        // it as a single tile: its tiles are planned at 1080 wide and at
        // most 1600 tall, and a tile seam must never replace the page cut.
        val maxCrop = if (width <= 1080) 1550 else 1550 * width / 1080
        val side = minOf((width * 0.80f).toInt(), maxCrop / 2)
        val up = minOf(side, heightA)
        val down = minOf(side, heightB)
        if (up < 80 || down < 80) return 1
        val crop = Bitmap.createBitmap(width, up + down, Bitmap.Config.ARGB_8888)
        val read = try {
            val canvas = Canvas(crop)
            canvas.drawBitmap(bitmapA, 0f, -(heightA - up).toFloat(), null)
            canvas.drawBitmap(bitmapB, 0f, up.toFloat(), null)
            engine.read(crop, TranslateSettings.sourceLanguage(context))
        } finally {
            if (!crop.isRecycled) crop.recycle()
        }
        // From here every box is pixels of the stitched pair, cut at heightA.
        val cropTop = (heightA - up).toFloat()
        val cropHeight = (up + down).toFloat()
        val originals = blocksA.map { toPairPixels(it, width, heightA, 0f) } +
            blocksB.map { toPairPixels(it, width, heightB, heightA.toFloat()) }
        val crossing = read.map { block ->
            block.copy(
                left = block.left * width,
                top = cropTop + block.top * cropHeight,
                right = block.right * width,
                bottom = cropTop + block.bottom * cropHeight,
                lineHeight = block.lineHeight * cropHeight,
                lineGap = block.lineGap * cropHeight,
            )
        }.filter { block ->
            // Really across the cut, whole inside the crop, and a bubble
            // rather than a strip of artwork. A block touching the crop's
            // own edge may be truncated by it, so it is never trusted.
            block.top < heightA - 4f && block.bottom > heightA + 4f &&
                block.top > cropTop + 12f &&
                block.bottom < cropTop + cropHeight - 12f &&
                block.width >= 12f && block.height >= 12f &&
                block.height <= width * 1.40f &&
                block.original.count { it.isLetter() } >= 2 &&
                // No page block it would replace may reach far past it:
                // that reading knows lines this crop did not, and losing
                // them would be worse than the split.
                originals.none { other ->
                    overlapShareOfSmaller(block, other) > 0.20f &&
                        (other.top < block.top - width * 0.10f ||
                            other.bottom > block.bottom + width * 0.10f)
                }
        }
        if (crossing.isEmpty()) {
            TranslateStore.timing("r69 boundary=$index triggered, nothing crosses")
            return 1
        }
        // Only the new bubbles are translated, through the page's own free
        // path. No page id: this is not a page, and the chapter session
        // must not lose a real page's context or doubts to it.
        val whole = engine.translateBlocks(
            crossing,
            TranslateSettings.sourceLanguage(context),
            TranslateSettings.TARGET_LANGUAGE,
            session,
            0L,
        ).filter { it.translated.isNotBlank() }
        if (whole.isEmpty()) {
            TranslateStore.timing("r69 boundary=$index crossing untranslated, kept")
            return 1
        }
        fun replaced(block: TranslateBlock, height: Int, offset: Float): Boolean {
            val pixels = toPairPixels(block, width, height, offset)
            return whole.any { overlapShareOfSmaller(it, pixels) > 0.20f }
        }
        val keptA = blocksA.filter { !replaced(it, heightA, 0f) }
        val keptB = blocksB.filter { !replaced(it, heightB, heightA.toFloat()) }
        // The whole bubble is stored on both pages, each in its own
        // coordinates, so it can reach past the edge (below 0 or past 1):
        // either page redrawn alone still knows the bubble entire.
        val newA = (keptA + whole.map { fromPairPixels(it, width, heightA, 0f) })
            .sortedWith(compareBy({ it.top }, { it.left }))
        val newB = (keptB + whole.map {
            fromPairPixels(it, width, heightB, heightA.toFloat())
        }).sortedWith(compareBy({ it.top }, { it.left }))

        val total = heightA + heightB
        val stitched = Bitmap.createBitmap(width, total, Bitmap.Config.ARGB_8888)
        var rendered: Bitmap? = null
        try {
            val canvas = Canvas(stitched)
            canvas.drawBitmap(bitmapA, 0f, 0f, null)
            canvas.drawBitmap(bitmapB, 0f, heightA.toFloat(), null)
            val pairBlocks = keptA.map {
                it.copy(top = it.top * heightA / total, bottom = it.bottom * heightA / total)
            } + keptB.map {
                it.copy(
                    top = (heightA + it.top * heightB) / total,
                    bottom = (heightA + it.bottom * heightB) / total,
                )
            } + whole.map {
                it.copy(
                    left = it.left / width,
                    top = it.top / total,
                    right = it.right / width,
                    bottom = it.bottom / total,
                    lineHeight = it.lineHeight / total,
                    lineGap = it.lineGap / total,
                )
            }
            val style = TranslateSettings.renderStyle(context)
            // The unmodified r65 renderer, on the pair as one page.
            val drawn = TranslateRenderer.render(
                stitched,
                pairBlocks,
                overlay,
                TranslateSettings.typeface(context),
                TranslateSettings.size(context).scale,
            ).first
            rendered = drawn
            val imageA = Bitmap.createBitmap(drawn, 0, 0, width, heightA)
            val imageB = Bitmap.createBitmap(drawn, 0, heightA, width, heightB)
            try {
                val uriA = store.write(keyA, newA, imageA, pinned = true, renderStyle = style)
                val uriB = store.write(keyB, newB, imageB, pinned = true, renderStyle = style)
                TranslateStore.set(pageA.id, TranslateState.Done(newA, uriA))
                TranslateStore.set(pageB.id, TranslateState.Done(newB, uriB))
            } finally {
                if (!imageA.isRecycled) imageA.recycle()
                if (!imageB.isRecycled) imageB.recycle()
            }
        } finally {
            rendered?.let { if (!it.isRecycled && it !== stitched) it.recycle() }
            if (!stitched.isRecycled) stitched.recycle()
        }
        TranslateStore.timing(
            "r69 boundary=$index repaired bubbles=${whole.size} " +
                "replaced=${blocksA.size - keptA.size}+${blocksB.size - keptB.size}",
        )
        return 2
    }

    private fun toPairPixels(
        block: TranslateBlock,
        width: Int,
        height: Int,
        offset: Float,
    ): TranslateBlock = block.copy(
        left = block.left * width,
        top = offset + block.top * height,
        right = block.right * width,
        bottom = offset + block.bottom * height,
        lineHeight = block.lineHeight * height,
        lineGap = block.lineGap * height,
    )

    private fun fromPairPixels(
        block: TranslateBlock,
        width: Int,
        height: Int,
        offset: Float,
    ): TranslateBlock = block.copy(
        left = block.left / width,
        top = (block.top - offset) / height,
        right = block.right / width,
        bottom = (block.bottom - offset) / height,
        lineHeight = block.lineHeight / height,
        lineGap = block.lineGap / height,
    )

    private fun overlapShareOfSmaller(a: TranslateBlock, b: TranslateBlock): Float {
        val w = minOf(a.right, b.right) - maxOf(a.left, b.left)
        val h = minOf(a.bottom, b.bottom) - maxOf(a.top, b.top)
        if (w <= 0f || h <= 0f) return 0f
        val smaller = minOf(a.width * a.height, b.width * b.height)
        return if (smaller > 0f) w * h / smaller else 0f
    }

    /**
     * Whether the pages' own blocks say a bubble may be cut here: text
     * hard against either edge, or text on both sides close enough across
     * the cut, and lined up, to be one bubble's lines. A block already
     * made whole at the other edge never triggers its neighbour.
     */
    private fun blocksNearCut(
        blocksA: List<TranslateBlock>,
        blocksB: List<TranslateBlock>,
        width: Int,
        heightA: Int,
        heightB: Int,
    ): Boolean {
        val above = blocksA.filter { it.bottom <= 1.001f }
        val below = blocksB.filter { it.top >= -0.001f }
        if (above.any { (1f - it.bottom) * heightA <= width * 0.07f }) return true
        if (below.any { it.top * heightB <= width * 0.07f }) return true
        for (a in above) {
            for (b in below) {
                val gap = (1f - a.bottom) * heightA + b.top * heightB
                val overlap = minOf(a.right, b.right) - maxOf(a.left, b.left)
                if (gap >= -8f && gap <= width * 0.20f && overlap > 0f) return true
            }
        }
        return false
    }

    /**
     * Lettering cut through, seen in the edge rows themselves: a flat
     * light or flat dark run continuing across the cut -- a bubble's
     * inside, or the gutter a box sits on -- with real ink against it in
     * the last rows of one page and the first rows of the next. Artwork
     * crosses a cut too, but it is not flat on both sides with ink hard
     * against both edges. On Ahmed's chapter this fires on 28 of 302
     * cuts, his Korean box among them, and the crop read then decides:
     * only a block that really crosses changes anything.
     */
    private fun inkAcrossCut(bitmapA: Bitmap, bitmapB: Bitmap): Boolean {
        val width = bitmapA.width
        val rows = 10
        val stripA = IntArray(width * rows)
        val stripB = IntArray(width * rows)
        bitmapA.getPixels(stripA, 0, width, 0, bitmapA.height - rows, width, rows)
        bitmapB.getPixels(stripB, 0, width, 0, 0, width, rows)
        val inkFloor = maxOf(16, 32 * width / 690)
        for (light in booleanArrayOf(true, false)) {
            val flatA = IntArray(width)
            val flatB = IntArray(width)
            val inkA = IntArray(width)
            val inkB = IntArray(width)
            for (row in 0 until rows) {
                for (x in 0 until width) {
                    val a = stripA[row * width + x]
                    val b = stripB[row * width + x]
                    if (flatPixel(a, light)) flatA[x]++
                    if (flatPixel(b, light)) flatB[x]++
                    if (row >= rows - 4 && inkPixel(a, light)) inkA[x]++
                    if (row < 4 && inkPixel(b, light)) inkB[x]++
                }
            }
            // Runs of columns flat on both sides, small gaps -- lettering,
            // a border -- bridged, exactly as measured on the chapter.
            val gap = maxOf(16, (width * 0.07f).toInt())
            var start = -1
            var last = -1
            fun runHolds(from: Int, to: Int): Boolean {
                if (from < 0 || to - from + 1 < width * 0.13f) return false
                var flat = 0
                var first = 0
                var second = 0
                for (x in from..to) {
                    flat += flatA[x] + flatB[x]
                    if (x >= from + 6 && x < to - 5) {
                        first += inkA[x]
                        second += inkB[x]
                    }
                }
                return flat.toFloat() / (20f * (to - from + 1)) >= 0.62f &&
                    first >= inkFloor && second >= inkFloor
            }
            for (x in 0 until width) {
                if (flatA[x] >= 5 && flatB[x] >= 5) {
                    if (start < 0) {
                        start = x
                    } else if (x - last > gap) {
                        if (runHolds(start, last)) return true
                        start = x
                    }
                    last = x
                }
            }
            if (runHolds(start, last)) return true
        }
        return false
    }

    private fun flatPixel(pixel: Int, light: Boolean): Boolean {
        val r = (pixel shr 16) and 0xFF
        val g = (pixel shr 8) and 0xFF
        val b = pixel and 0xFF
        return if (light) minOf(r, g, b) >= 232 else maxOf(r, g, b) <= 38
    }

    private fun inkPixel(pixel: Int, light: Boolean): Boolean {
        val r = (pixel shr 16) and 0xFF
        val g = (pixel shr 8) and 0xFF
        val b = pixel and 0xFF
        return if (light) maxOf(r, g, b) <= 150 else minOf(r, g, b) >= 170
    }

'''

rep(RUNNER, "    /**\n     * The translated page if it is already on the disk",
    BRIDGE + "    /**\n     * The translated page if it is already on the disk")

# ---------------------------------------------------------------------------
# r69, second half: bubbles that were never translated at all.
# ---------------------------------------------------------------------------

# 1. A retry read never reduces coverage. One shared rule for both retry
#    sites (inverted in MlKitOcrEngine, native-resolution in
#    PageTranslationEngine), so they cannot drift apart.
rep(CLEANUP, """    fun qualityOf(blocks: List<TranslateBlock>): Double =
        quality(blocks.joinToString(" ") { it.original })
""", '''    fun qualityOf(blocks: List<TranslateBlock>): Double =
        quality(blocks.joinToString(" ") { it.original })

    /**
     * r69: which OCR read of a tile to keep, without ever losing bubbles.
     * [quality] only sees Latin tokens and returns 1.0 when there are none,
     * so a Korean tile whose one Latin sound effect came back garbled
     * scored near 0, and an inverted read that had lost most of its
     * bubbles but carried no Latin scored a perfect 1.0 and replaced the
     * whole tile. Now a second read wins only on quality as before, for
     * Korean only when it still carries at least 85% of the baseline's
     * Hangul syllables, and even then every baseline bubble it does not
     * cover -- under 30% overlap with any of its blocks, and its centre
     * outside every block grown by 10% -- is kept beside it. An empty
     * baseline accepts a non-empty retry; an empty retry changes nothing.
     */
    fun chooseRetryRead(
        first: List<TranslateBlock>,
        second: List<TranslateBlock>,
        language: String,
        label: String,
    ): List<TranslateBlock> {
        if (second.isEmpty()) return first
        if (first.isEmpty()) {
            TranslateStore.record("r69 ocr $label: empty tile, retry found ${second.size}")
            return second
        }
        if (qualityOf(second) <= qualityOf(first)) return first
        if (language == "ko") {
            val before = first.sumOf { b -> b.original.count { it in '\\uAC00'..'\\uD7A3' } }
            val after = second.sumOf { b -> b.original.count { it in '\\uAC00'..'\\uD7A3' } }
            if (before > 0 && after * 100 < before * 85) {
                TranslateStore.record(
                    "r69 ocr $label rejected: hangul $before->$after " +
                        "blocks ${first.size}->${second.size}",
                )
                return first
            }
        }
        val orphans = first.filter { baseline ->
            val maxOverlap = second.maxOfOrNull { overlapShare(baseline, it) } ?: 0f
            val centreX = (baseline.left + baseline.right) / 2f
            val centreY = (baseline.top + baseline.bottom) / 2f
            maxOverlap < 0.30f && second.none { block ->
                val padX = block.width * 0.10f
                val padY = block.height * 0.10f
                centreX in (block.left - padX)..(block.right + padX) &&
                    centreY in (block.top - padY)..(block.bottom + padY)
            }
        }
        TranslateStore.record(
            "r69 ocr $label won: blocks ${first.size}->${second.size} " +
                "orphans kept=${orphans.size}",
        )
        return (second + orphans).sortedWith(compareBy({ it.top }, { it.left }))
    }
''')

# Inverted retry, and an empty tile gets it too (white lettering on dark
# art can read as nothing at all the first time).
rep(MLKIT, """        if (first.isEmpty() || !TranslateTextCleanup.needsOcrRetry(first)) return first
        val inverted = invert(bitmap) ?: return first
        try {
            val second = readBlocks(recognizer, inverted, language, refine = false)
            return if (TranslateTextCleanup.qualityOf(second) >
                TranslateTextCleanup.qualityOf(first)
            ) {
                TranslateStore.record("ocr inverted pass won")
                second
            } else {
                first
            }
        } finally {
""", """        // r69: an empty tile is retried too -- white lettering on dark art
        // can read as nothing the first time -- and a winning retry can
        // never carry fewer bubbles than the baseline (chooseRetryRead).
        if (first.isNotEmpty() && !TranslateTextCleanup.needsOcrRetry(first)) return first
        val inverted = invert(bitmap) ?: return first
        try {
            val second = readBlocks(recognizer, inverted, language, refine = false)
            return TranslateTextCleanup.chooseRetryRead(first, second, language, "inverted")
        } finally {
""")

# Native-resolution retry of a downscaled tile: same rule.
rep(ENGINE, """                                    val native = ocr.read(region, source, priority)
                                    if (TranslateTextCleanup.qualityOf(native) >
                                        TranslateTextCleanup.qualityOf(blocks)
                                    ) {
                                        blocks = native
                                    }
""", """                                    val native = ocr.read(region, source, priority)
                                    // r69: same coverage rule as the inverted
                                    // retry; a prettier read with fewer
                                    // bubbles never replaces the tile.
                                    blocks = TranslateTextCleanup.chooseRetryRead(
                                        blocks, native, source, "native",
                                    )
""")

# 2. One-character lines, guarded. A Hangul syllable is a whole word's
#    worth of meaning, a lone line inside a block is part of that bubble,
#    and a letter or digit 14px tall is lettering, not a speck.
rep(MLKIT, "    /** One baseline line: its box is fixed, only [text] may be replaced. */\n",
    '''    /**
     * r69: whether an OCR line is kept. Two characters or more as before;
     * one character only when it is a Hangul syllable, when its block has
     * other lines (it is part of that bubble), or when its letter/digit
     * box is at least 14px tall. Punctuation-only is still dropped.
     */
    private fun keepOcrLine(text: String, boxHeight: Int, blockLines: Int): Boolean {
        if (text.none { it.isLetterOrDigit() }) return false
        if (text.length >= 2) return true
        return text[0] in '\\uAC00'..'\\uD7A3' || blockLines > 1 || boxHeight >= 14
    }

    /** One baseline line: its box is fixed, only [text] may be replaced. */
''')
rep(MLKIT, "                    if (text.length < 2 || text.none { it.isLetterOrDigit() }) continue\n",
    "                    if (!keepOcrLine(text, box.bottom - box.top, block.lines.size)) continue\n")
# Crop re-reads: same guard, no block to belong to; acceptCrop's length
# ratio still decides whether the crop may replace the baseline line.
rep(MLKIT, "            if (text.length < 2 || text.none { it.isLetterOrDigit() }) {\n",
    "            if (!keepOcrLine(text, box.bottom - box.top, 1)) {\n")

# 3. No-text: truly empty only, keyed by version and language. Old marks
#    are simply never read again; deletion clears every form, old included.
rep(CACHE, '    private fun noTextName(pageId: Long): String = ".notext-$pageId"\n',
    '''    // r69: keyed by translation version and source language, so a page
    // settled as no-text by an older layer, or in the other language, is
    // read again instead of staying blank for ever. Old unkeyed marks
    // are never read; clearChapter still deletes them.
    private fun noTextName(
        pageId: Long,
        language: String = TranslateSettings.sourceLanguage(),
    ): String = ".notext-v$TRANSLATION_VERSION-$language-$pageId"
''')
rep(CACHE, "            File(scratchRoot, noTextName(pageId)).delete()\n",
    '''            // r69: both languages' current marks and the old unkeyed one.
            for (language in arrayOf("en", "ko")) {
                File(scratchRoot, noTextName(pageId, language)).delete()
            }
            File(scratchRoot, ".notext-$pageId").delete()
''')
rep(RUNNER, """                if (blocks.sumOf { block -> block.original.count { it.isLetter() } } < MIN_OCR_LETTERS) {
                    // No usable text: draw the original, do not contact either translator, and
                    // remember it so this page is settled rather than pending for ever.
""", """                if (blocks.isEmpty()) {
                    // r69: truly empty only. A page whose whole text is one
                    // Hangul syllable or a stat number is a page with text,
                    // not a no-text page settled blank for ever. Draw the
                    // original, do not contact either translator, and
                    // remember it so this page is settled rather than pending.
""")
rep(RUNNER, "    private const val MIN_OCR_LETTERS = 2\n", "")

# 4. Blank answers. Korean is dense: correct Arabic routinely runs over
#    three times its length, so the old length rule flagged normal Korean
#    bad, doubled its requests and invited the rate limit that blanks
#    bubbles. Hangul gets 5x in every length test; English is unchanged.
rep(ENGINE, """        // Arabic runs longer than English, but not three times longer.
        if (text.length >= 20 && answer.length > text.length * 3) return true
""", '''        // Arabic runs longer than English, but not three times longer.
        // r69: Korean packs far more into a character, so correct Arabic
        // over 3x a Hangul bubble is normal, not bad; Hangul gets 5x.
        val hangul = text.any { it in '\\uAC00'..'\\uD7A3' }
        if (text.length >= 20 && answer.length > text.length * (if (hangul) 5 else 3)) {
            return true
        }
''')
rep(MEMORY, """        if ((src.length >= 20 && out.length > src.length * 3) ||
            (out.length >= 30 && out.length > src.length * 6)
        ) {
            points += 4
        }
""", '''        // r69: Hangul at 5x only, no short-bubble 6x clause -- a short
        // Korean line correctly becomes a much longer Arabic sentence.
        val hangul = src.any { it in '\\uAC00'..'\\uD7A3' }
        val overlong = if (hangul) {
            src.length >= 20 && out.length > src.length * 5
        } else {
            (src.length >= 20 && out.length > src.length * 3) ||
                (out.length >= 30 && out.length > src.length * 6)
        }
        if (overlong) points += 4
''')
rep(MEMORY, "        if (source.length >= 20 && out.length > source.length * 7 / 2) return false\n",
    '''        // r69: the same Hangul allowance, or a correct Korean review
        // candidate was refused for being the length Arabic needs.
        val limit = if (source.any { it in '\\uAC00'..'\\uD7A3' }) {
            source.length * 5
        } else {
            source.length * 7 / 2
        }
        if (source.length >= 20 && out.length > limit) return false
''')

# Blanks first inside the existing caps (a garbled bubble can score over
# a blank's 10 and push it out of the review), per page and per chapter.
rep(ENGINE, "            }.sortedByDescending { it.score }.take(MAX_DOUBTFUL_PER_PAGE)\n",
    """            }.sortedWith(
                compareByDescending<SuspiciousBubble> { it.current.isBlank() }
                    .thenByDescending { it.score },
            ).take(MAX_DOUBTFUL_PER_PAGE)
""")
rep(MEMORY, """        val items = collected.values.flatten()
            .sortedByDescending { it.score }
            .take(MAX_REVIEW_BUBBLES)
""", """        // r69: blank bubbles first, then worst score, inside the same cap.
        val items = collected.values.flatten()
            .sortedWith(
                compareByDescending<SuspiciousBubble> { it.current.isBlank() }
                    .thenByDescending { it.score },
            )
            .take(MAX_REVIEW_BUBBLES)
""")
rep(MEMORY, '''            "r62 review chapter=$chapterId suspicious=${items.size} " +
                "ai=$aiFixed google=$googleFixed",
''', '''            "r62 review chapter=$chapterId suspicious=${items.size} " +
                "blanks=${items.count { it.current.isBlank() }} " +
                "ai=$aiFixed google=$googleFixed",
''')

# A blank answer still reaches the output guard: a bubble that is only a
# sound is answered locally there, blank included, instead of being
# dropped before the guard ever saw it. What stays blank is counted.
rep(ENGINE, """        return unique.mapNotNull { block ->
            val raw = translations[block.original.trim()]?.takeIf { it.isNotBlank() }
                ?: return@mapNotNull null
            val translated = TranslateTextCleanup.guardOutput(block.original, raw)
            if (translated.isBlank()) null else block.copy(translated = translated)
        }
""", """        val done = unique.mapNotNull { block ->
            // r69: blank goes through the guard too -- a lone interjection
            // is answered locally there instead of vanishing here.
            val raw = translations[block.original.trim()].orEmpty()
            val translated = TranslateTextCleanup.guardOutput(block.original, raw)
            if (translated.isBlank()) null else block.copy(translated = translated)
        }
        if (done.size < unique.size) {
            TranslateStore.record(
                "r69 blanks left=${unique.size - done.size} of ${unique.size} page=$pageId",
            )
        }
        return done
""")

print('r69: boundary bridge + missing bubbles; renderer, grouping, tiling untouched')
