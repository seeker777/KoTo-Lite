#!/usr/bin/env python3
"""KoTo Lite r62: per-line OCR crop preprocessing before ML Kit (no regression).

Ahmed approved bubble-image preprocessing (crop / upscale / contrast), with
the hard rule that ordinary text must not get worse. So this does NOT
preprocess the page and hope: the original ML Kit read of the tile stays the
baseline, byte for byte, and only individual LINES that look doubtful are
read a second time from a preprocessed crop. A crop read replaces the
baseline line only when it is clearly better; otherwise the baseline stands.

Which lines pay for a second read (worst first, capped per tile):
- garbled English: TranslateTextCleanup.quality() < 0.75 -- the existing
  dictionary scorer, so "THEDEMON KNG" / "UIIMAN UCDTC" / vowelless
  fragments / merged words trip it, ordinary dialogue (1.0) does not;
- low ML Kit line confidence (< 0.86; 0 means the old Play services build
  does not report confidence, and is treated as unknown, never as low);
- small text (line box <= 26 px at OCR resolution) that is not already
  read with high confidence -- this is the shut->shout / he'll->hell class,
  where the wrong word is a real dictionary word and only a bigger, cleaner
  image plus a confidence gain can expose it;
- Korean: a line that is mostly not Hangul syllables, carries isolated
  jamo, or is small / low-confidence by the same rules.

The crop: the line box plus padding, polarity-normalised (a dark crop --
white display lettering on dark art -- is inverted to black-on-light, a
light speech bubble is left alone), grayscale with a percentile contrast
stretch (gain capped at 2.2, centred, never hard-binarised: binarising
thin manhwa lettering eats strokes and apostrophes), upscaled toward a
96 px line height (1.5x-3x, output capped at 1600x640 so a native-
resolution display line cannot blow up memory), on a white border so ML Kit
sees quiet margin around the glyphs. Only Bitmap/Canvas/ColorMatrix: no new
model, no new dependency, no APK growth beyond this code.

Acceptance, deliberately strict (a crop can lose, never quietly win):
- the candidate's letter/digit count must be 0.6x-1.6x the baseline, so a
  truncated line or a neighbour bleeding in is rejected (lines whose centre
  falls outside the expected line band are dropped before that);
- English: dictionary quality must either jump by >= 0.10 to at least 0.5
  (garble -> real words), or not drop at all while ML Kit confidence rises
  by >= 0.08 (real-word substitution corrected by the bigger image).
  Garble swapped for different garble, and any quality drop, lose;
- Korean: the same shape on Hangul-syllable ratio instead of the dictionary;
- trailing .!?… the crop dropped is restored from the baseline.

Coordinates never change: only a line's text can be replaced, so bubble
boxes, paragraph joining, rendering and the cache see the same geometry as
r61. The pre-existing whole-tile inverted retry stays as the fallback when a
tile is STILL garbled after crop retries (it can find text the first read
missed entirely), but it no longer runs crop retries of its own, and the
native-resolution retry in PageTranslationEngine is untouched. Bounds: at
most 12 crop reads per tile, worst lines first, 6 s of crop work per tile,
10 s per crop read, every crop bitmap recycled, cancellation honoured
between crops. Clean tiles pay nothing.
"""
import sys

P = ('app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
     'MlKitOcrEngine.kt')


def die(message):
    print('r62: ' + message)
    sys.exit(1)


s = open(P, encoding='utf-8').read()

if 'refineLines' in s and 'preprocessCrop' in s:
    print('r62: OCR crop preprocessing already applied, nothing to do')
    sys.exit(0)


def rep(old, new, count=1):
    global s
    found = s.count(old)
    if found != count:
        die('expected %d occurrence(s) of %r, found %d' % (count, old[:70], found))
    s = s.replace(old, new)


# --------------------------------------------------------------- imports
rep('import android.graphics.Canvas\n',
    'import android.graphics.Canvas\nimport android.graphics.Color\n')
rep('import android.graphics.Paint\n',
    'import android.graphics.Paint\nimport android.graphics.Rect\n')
rep('import kotlinx.coroutines.Dispatchers\n',
    'import kotlinx.coroutines.Dispatchers\n'
    'import kotlinx.coroutines.currentCoroutineContext\n'
    'import kotlinx.coroutines.ensureActive\n')
rep('import kotlin.math.min\n',
    'import kotlin.math.min\nimport kotlin.math.roundToInt\n')

# ------------------------------------- language reaches the OCR read path
rep('                readBlocksWithRetry(recognizer, bitmap)\n',
    '                readBlocksWithRetry(recognizer, bitmap, language)\n')
rep('''    private suspend fun readBlocks(
        recognizer: TextRecognizer,
        bitmap: Bitmap,
    ): List<TranslateBlock> = withContext(Dispatchers.IO) {
''',
    '''    private suspend fun readBlocks(
        recognizer: TextRecognizer,
        bitmap: Bitmap,
        language: String,
        refine: Boolean,
    ): List<TranslateBlock> = withContext(Dispatchers.IO) {
''')
rep('''    private suspend fun readBlocksWithRetry(
        recognizer: TextRecognizer,
        bitmap: Bitmap,
    ): List<TranslateBlock> {
        val first = readBlocks(recognizer, bitmap)
''',
    '''    private suspend fun readBlocksWithRetry(
        recognizer: TextRecognizer,
        bitmap: Bitmap,
        language: String,
    ): List<TranslateBlock> {
        // Baseline read, with doubtful lines re-read from preprocessed crops.
        val first = readBlocks(recognizer, bitmap, language, refine = true)
''')
rep('            val second = readBlocks(recognizer, inverted)\n',
    '            val second = readBlocks(recognizer, inverted, language, refine = false)\n')

# --------------------------- collect lines first, refine, then build areas
# Same lines, same filters, same boxes as r61; the loop is split in two only
# so doubtful lines can be ranked worst-first before the per-tile crop cap
# is spent, instead of whichever bubble ML Kit happened to list first.
START = '            var lineCount = 0\n'
END = '            if (areas.isEmpty()) return@withContext emptyList()\n'
if s.count(START) != 1 or s.count(END) != 1:
    die('line-loop anchors not unique (%d, %d)' % (s.count(START), s.count(END)))
head, rest = s.split(START, 1)
segment, tail = rest.split(END, 1)
for fragment in ('for (block in result.textBlocks)',
                 'if (text.length < 2 || text.none { it.isLetterOrDigit() }) continue',
                 'lineHeight = max(lineHeight, (box.bottom - box.top).toFloat())',
                 'text = texts.joinToString(" "),',
                 'lineHeight = lineHeight.coerceAtLeast(1f),'):
    if fragment not in segment:
        die('r61 line loop changed shape, missing %r' % fragment)
if 'sameParagraph' in segment or 'TranslateBlock(' in segment:
    die('line-loop segment swallowed more than the r61 loop')

NEW_LOOP = '''            var lineCount = 0
            val blockLines = ArrayList<List<RawLine>>()
            for (block in result.textBlocks) {
                val lines = ArrayList<RawLine>()
                for (line in block.lines) {
                    val box = line.boundingBox ?: continue
                    val text = line.text.trim()
                    if (text.length < 2 || text.none { it.isLetterOrDigit() }) continue
                    lines.add(RawLine(text, Rect(box), line.confidence))
                    lineCount++
                }
                if (lines.isNotEmpty()) blockLines.add(lines)
            }
            // Only a line's text can change in here, never its box, so the
            // areas below have exactly the geometry the baseline read gave.
            if (refine) refineLines(recognizer, bitmap, language, blockLines.flatten())
            val areas = ArrayList<Area>()
            for (lines in blockLines) {
                areas.add(
                    Area(
                        text = lines.joinToString(" ") { it.text },
                        left = lines.minOf { it.box.left }.toFloat(),
                        top = lines.minOf { it.box.top }.toFloat(),
                        right = lines.maxOf { it.box.right }.toFloat(),
                        bottom = lines.maxOf { it.box.bottom }.toFloat(),
                        lineHeight = lines.maxOf { it.box.bottom - it.box.top }
                            .toFloat().coerceAtLeast(1f),
                    ),
                )
            }
'''
s = head + NEW_LOOP + END + tail

# ------------------------------------------------- the crop retry itself
KOTLIN = r'''    /** One baseline line: its box is fixed, only [text] may be replaced. */
    private class RawLine(var text: String, val box: Rect, val confidence: Float)

    /** A preprocessed crop and where the original line sits inside it. */
    private class Crop(val bitmap: Bitmap, val expected: Rect)

    /**
     * Re-reads the doubtful lines of a tile from preprocessed crops, worst
     * first. The baseline read is the default for every line: a crop only
     * wins through [acceptCrop], so clean dialogue cannot be traded for a
     * prettier-looking mistake. Capped in count and in time, because a
     * chapter is dozens of tiles and OCR speed is Ahmed's second rule.
     */
    private suspend fun refineLines(
        recognizer: TextRecognizer,
        bitmap: Bitmap,
        language: String,
        lines: List<RawLine>,
    ) {
        val doubtful = lines.mapNotNull { line ->
            refinePriority(line, language)?.let { it to line }
        }.sortedBy { it.first }.take(MAX_CROP_RETRIES)
        if (doubtful.isEmpty()) return
        val deadline = System.currentTimeMillis() + REFINE_BUDGET_MS
        var attempted = 0
        var replaced = 0
        for ((_, line) in doubtful) {
            currentCoroutineContext().ensureActive()
            if (System.currentTimeMillis() > deadline) break
            val crop = preprocessCrop(bitmap, line.box) ?: continue
            attempted++
            try {
                val (candidate, confidence) = readCrop(recognizer, crop) ?: continue
                if (!acceptCrop(language, line.text, line.confidence, candidate, confidence)) {
                    continue
                }
                // A bigger image sometimes loses the final "!" the baseline
                // had; punctuation is meaning, keep the baseline's.
                val tail = line.text.takeLastWhile { it in ".!?…" }
                line.text = if (tail.isNotEmpty() &&
                    candidate.lastOrNull()?.let { it in ".!?…" } != true
                ) {
                    candidate + tail
                } else {
                    candidate
                }
                replaced++
            } finally {
                crop.bitmap.recycle()
            }
        }
        if (attempted > 0) {
            TranslateStore.record("ocr crop retries=$attempted replaced=$replaced")
        }
    }

    /**
     * How doubtful a baseline line is, lower = worse, or null when it is not
     * worth a second read. English garble is judged by the existing
     * dictionary scorer ("THEDEMON KNG" scores near zero, dialogue 1.0),
     * Korean by Hangul syllables; both also trip on low ML Kit confidence
     * and on small text that was not already read confidently, which is
     * where a wrong-but-real word (shut read as shout) hides. Confidence 0
     * means this Play services build does not report it: unknown, not low.
     */
    private fun refinePriority(line: RawLine, language: String): Double? {
        if (line.text.count { it.isLetter() } < 3) return null
        val confidence = line.confidence
        val lowConfidence = confidence > 0f && confidence < 0.86f
        val small = line.box.bottom - line.box.top <= 26 &&
            (confidence <= 0f || confidence < 0.93f)
        val score = if (language == "ko") {
            val ratio = hangulRatio(line.text)
            val jamo = line.text.any { it in '\u1100'..'\u11FF' || it in '\u3131'..'\u318F' }
            if (ratio >= 0.6 && !jamo && !lowConfidence && !small) return null
            ratio
        } else {
            val quality = TranslateTextCleanup.quality(line.text)
            if (quality >= 0.75 && !lowConfidence && !small) return null
            quality
        }
        return score + if (confidence > 0f) confidence * 0.25 else 0.2
    }

    private fun hangulRatio(text: String): Double {
        val letters = text.filter { it.isLetter() }
        if (letters.isEmpty()) return 0.0
        return letters.count { it in '\uAC00'..'\uD7A3' }.toDouble() / letters.length
    }

    /**
     * Whether a crop read may replace the baseline line. Strict on purpose:
     * comparable length (no truncation, no neighbour bleeding in), and then
     * either a real quality jump into readable text, or no quality drop at
     * all with a clear ML Kit confidence gain. Different garble never wins.
     */
    private fun acceptCrop(
        language: String,
        baseline: String,
        baselineConfidence: Float,
        candidate: String,
        candidateConfidence: Float,
    ): Boolean {
        fun letters(text: String) = text.count { it.isLetterOrDigit() }
        if (letters(baseline) == 0 || candidate.equals(baseline, ignoreCase = true)) {
            return false
        }
        val ratio = letters(candidate).toDouble() / letters(baseline)
        if (ratio !in 0.6..1.6) return false
        val confidenceGain = if (baselineConfidence > 0f && candidateConfidence > 0f) {
            candidateConfidence - baselineConfidence
        } else {
            0f
        }
        if (language == "ko") {
            val before = hangulRatio(baseline)
            val after = hangulRatio(candidate)
            return after >= 0.6 &&
                (after >= before + 0.15 || (after >= before && confidenceGain >= 0.08f))
        }
        val before = TranslateTextCleanup.quality(baseline)
        val after = TranslateTextCleanup.quality(candidate)
        return (after >= 0.5 && after >= before + 0.10) ||
            (before >= 0.5 && after >= before && confidenceGain >= 0.08f)
    }

    /**
     * The line, padded, polarity-normalised, grayscale, contrast-stretched
     * and upscaled on a white border. Dark crops (white display lettering
     * on dark art) are inverted to black-on-light; light bubbles keep their
     * polarity. The stretch is percentile-based, centred and gain-capped,
     * never a hard binarise: thin strokes and apostrophes must survive.
     * Output size is capped, so a native-resolution display line is scaled
     * down to the cap instead of allocating an unbounded bitmap.
     */
    private fun preprocessCrop(bitmap: Bitmap, box: Rect): Crop? = runCatching<Crop?> {
        val lineHeight = (box.bottom - box.top).coerceAtLeast(1)
        val padX = max(10, (lineHeight * 0.7f).roundToInt())
        val padY = max(6, (lineHeight * 0.35f).roundToInt())
        val left = (box.left - padX).coerceAtLeast(0)
        val top = (box.top - padY).coerceAtLeast(0)
        val right = (box.right + padX).coerceAtMost(bitmap.width)
        val bottom = (box.bottom + padY).coerceAtMost(bitmap.height)
        val srcWidth = right - left
        val srcHeight = bottom - top
        if (srcWidth < 8 || srcHeight < 8) return@runCatching null

        // Luminance of a sample grid: enough for polarity and percentiles,
        // bounded whatever the page resolution is.
        val samples = ArrayList<Int>()
        val stepX = max(1, srcWidth / 64)
        val stepY = max(1, srcHeight / 32)
        var y = top
        while (y < bottom) {
            var x = left
            while (x < right) {
                val colour = bitmap.getPixel(x, y)
                samples.add(
                    (Color.red(colour) * 299 + Color.green(colour) * 587 +
                        Color.blue(colour) * 114) / 1000,
                )
                x += stepX
            }
            y += stepY
        }
        if (samples.isEmpty()) return@runCatching null
        samples.sort()
        fun percentile(p: Double): Float =
            samples[((samples.size - 1) * p).roundToInt().coerceIn(0, samples.size - 1)]
                .toFloat()
        val low = percentile(0.05)
        val high = percentile(0.95)
        // The crop is mostly background, so the median says which way round
        // the lettering is.
        val darkBackground = percentile(0.5) < 128f
        val range = (high - low).coerceAtLeast(1f)
        val gain = if (range < 36f) 1.15f else (255f / range).coerceIn(1f, 2.2f)
        val slope = if (darkBackground) -gain else gain
        val offset = 127.5f - slope * (low + high) / 2f

        val desired = (96f / lineHeight).coerceIn(1.5f, 3f)
        val scale = min(desired, min(1600f / srcWidth, 640f / srcHeight))
            .coerceAtLeast(0.25f)
        val border = 20
        val outWidth = (srcWidth * scale).roundToInt().coerceAtLeast(1) + border * 2
        val outHeight = (srcHeight * scale).roundToInt().coerceAtLeast(1) + border * 2
        val out = Bitmap.createBitmap(outWidth, outHeight, Bitmap.Config.ARGB_8888)
        val paint = Paint().apply {
            isFilterBitmap = true
            isAntiAlias = true
            colorFilter = ColorMatrixColorFilter(
                ColorMatrix(
                    floatArrayOf(
                        slope * 0.299f, slope * 0.587f, slope * 0.114f, 0f, offset,
                        slope * 0.299f, slope * 0.587f, slope * 0.114f, 0f, offset,
                        slope * 0.299f, slope * 0.587f, slope * 0.114f, 0f, offset,
                        0f, 0f, 0f, 1f, 0f,
                    ),
                ),
            )
        }
        val canvas = Canvas(out)
        canvas.drawColor(Color.WHITE)
        canvas.drawBitmap(
            bitmap,
            Rect(left, top, right, bottom),
            Rect(border, border, outWidth - border, outHeight - border),
            paint,
        )
        Crop(
            out,
            Rect(
                border + ((box.left - left) * scale).roundToInt(),
                border + ((box.top - top) * scale).roundToInt(),
                border + ((box.right - left) * scale).roundToInt(),
                border + ((box.bottom - top) * scale).roundToInt(),
            ),
        )
    }.getOrNull()

    /**
     * Reads one crop and keeps only the lines that sit in the original
     * line's band: the padding can catch the edge of the bubble line above
     * or below, and a neighbour must never be glued onto this line. A line
     * ML Kit split in two horizontally is joined back in reading order.
     */
    private fun readCrop(recognizer: TextRecognizer, crop: Crop): Pair<String, Float>? {
        val result = try {
            Tasks.await(
                recognizer.process(InputImage.fromBitmap(crop.bitmap, 0)),
                10,
                TimeUnit.SECONDS,
            )
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return null
        }
        val expected = crop.expected
        val expectedHeight = (expected.bottom - expected.top).coerceAtLeast(1)
        val lines = result.textBlocks.flatMap { it.lines }.mapNotNull { line ->
            val box = line.boundingBox ?: return@mapNotNull null
            val text = line.text.trim()
            if (text.length < 2 || text.none { it.isLetterOrDigit() }) {
                null
            } else {
                Triple(text, box, line.confidence)
            }
        }.filter { (_, box, _) ->
            val centreY = (box.top + box.bottom) / 2f
            centreY in (expected.top - expectedHeight * 0.4f)..
                (expected.bottom + expectedHeight * 0.4f) &&
                box.right > expected.left - expectedHeight &&
                box.left < expected.right + expectedHeight
        }.sortedBy { it.second.left }
        if (lines.isEmpty()) return null
        val confidences = lines.map { it.third }.filter { it > 0f }
        val confidence = if (confidences.isEmpty()) {
            0f
        } else {
            confidences.sum() / confidences.size
        }
        return lines.joinToString(" ") { it.first } to confidence
    }

'''
rep('    private fun invert(bitmap: Bitmap): Bitmap? = runCatching {\n',
    KOTLIN + '    private fun invert(bitmap: Bitmap): Bitmap? = runCatching {\n')

rep('        const val OCR_CONCURRENCY = 2\n',
    '''        const val OCR_CONCURRENCY = 2

        /** Crop re-reads per tile, worst lines first: clean tiles pay none. */
        const val MAX_CROP_RETRIES = 12

        /** Wall clock a tile may spend on crop re-reads before keeping the baseline. */
        const val REFINE_BUDGET_MS = 6_000L
''')

# -------------------------------------- post-conditions, both sides
for fragment in (
        # new behaviour
        'refineLines(recognizer, bitmap, language, blockLines.flatten())',
        'private fun preprocessCrop(bitmap: Bitmap, box: Rect): Crop?',
        'private fun acceptCrop(',
        'line.confidence',
        'crop.bitmap.recycle()',
        'MAX_CROP_RETRIES = 12',
        'refine = true',
        'refine = false',
        # r61 behaviour that must survive untouched
        'TranslateTextCleanup.needsOcrRetry(first)',
        'TranslateTextCleanup.qualityOf(second)',
        '"ocr inverted pass won"',
        'private fun invert(bitmap: Bitmap)',
        'private fun sameParagraph(previous: Area, next: Area): Boolean',
        'KoreanTextRecognizerOptions.Builder().build()',
        'TextRecognizerOptions.DEFAULT_OPTIONS',
        'PriorityGate(OCR_CONCURRENCY)',
        'Tasks.await(recognizer.process(image), 60, TimeUnit.SECONDS)',
        'if (text.length < 2 || text.none { it.isLetterOrDigit() }) continue',
):
    assert fragment in s, 'r62 post-condition missing: ' + fragment
assert s.count('readBlocks(recognizer, bitmap)') == 0, 'stale readBlocks call'
assert s.count('readBlocksWithRetry(recognizer, bitmap)') == 0, 'stale retry call'
# No new dependency or model sneaks in through an import.
for line in s.splitlines():
    if line.startswith('import ') and not line.startswith((
            'import android.', 'import com.google.android.gms.tasks.',
            'import com.google.mlkit.', 'import kotlinx.coroutines.',
            'import java.util.concurrent.', 'import kotlin.math.')):
        die('unexpected import: ' + line)

open(P, 'w', encoding='utf-8').write(s)
print('r62: per-line OCR crop preprocessing (upscale/contrast/polarity), '
      'baseline kept unless the crop is clearly better')
