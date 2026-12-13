package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.concurrent.TimeUnit
import kotlin.math.max
import kotlin.math.min

/**
 * On-device text detection with ML Kit. The page image never leaves the phone; only the text that
 * comes out of here goes to the translation endpoint.
 *
 * One ML Kit text block is one bubble: its lines are joined into a single string, so a narration box
 * whose lines are spaced far apart is translated as one sentence and drawn in one box. Only blocks
 * that sit tightly one under the other are joined further, which covers a bubble ML Kit itself split
 * in two without ever joining two separate bubbles.
 */
class MlKitOcrEngine : OcrEngine {

    override val id: String = "mlkit"

    private val recognizer by lazy {
        TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    }

    override suspend fun read(bitmap: Bitmap, language: String): List<TranslateBlock> =
        withContext(Dispatchers.IO) {
            val image = InputImage.fromBitmap(bitmap, 0)
            val result = Tasks.await(recognizer.process(image), 60, TimeUnit.SECONDS)
            val width = bitmap.width.toFloat()
            val height = bitmap.height.toFloat()
            if (width <= 0f || height <= 0f) return@withContext emptyList()

            var lineCount = 0
            val areas = ArrayList<Area>()
            for (block in result.textBlocks) {
                val texts = ArrayList<String>()
                var left = Float.MAX_VALUE
                var top = Float.MAX_VALUE
                var right = -Float.MAX_VALUE
                var bottom = -Float.MAX_VALUE
                var lineHeight = 0f
                for (line in block.lines) {
                    val box = line.boundingBox ?: continue
                    val text = line.text.trim()
                    if (text.length < 2 || text.none { it.isLetterOrDigit() }) continue
                    texts.add(text)
                    lineCount++
                    lineHeight = max(lineHeight, (box.bottom - box.top).toFloat())
                    left = min(left, box.left.toFloat())
                    top = min(top, box.top.toFloat())
                    right = max(right, box.right.toFloat())
                    bottom = max(bottom, box.bottom.toFloat())
                }
                if (texts.isEmpty()) continue
                areas.add(
                    Area(
                        text = texts.joinToString(" "),
                        left = left,
                        top = top,
                        right = right,
                        bottom = bottom,
                        lineHeight = lineHeight.coerceAtLeast(1f),
                    ),
                )
            }
            if (areas.isEmpty()) return@withContext emptyList()
            areas.sortWith(compareBy({ it.top }, { it.left }))

            val paragraphs = ArrayList<MutableList<Area>>()
            var current = ArrayList<Area>()
            for (area in areas) {
                val previous = current.lastOrNull()
                if (previous != null && !sameParagraph(previous, area)) {
                    paragraphs.add(current)
                    current = ArrayList()
                }
                current.add(area)
            }
            if (current.isNotEmpty()) paragraphs.add(current)

            val blocks = paragraphs.mapNotNull { paragraph ->
                val left = paragraph.minOf { it.left }
                val top = paragraph.minOf { it.top }
                val right = paragraph.maxOf { it.right }
                val bottom = paragraph.maxOf { it.bottom }
                if (right - left < 4f || bottom - top < 4f) return@mapNotNull null
                TranslateBlock(
                    original = paragraph.joinToString(" ") { it.text }.replace(Regex("\\s+"), " ").trim(),
                    translated = "",
                    left = (left / width).coerceIn(0f, 1f),
                    top = (top / height).coerceIn(0f, 1f),
                    right = (right / width).coerceIn(0f, 1f),
                    bottom = (bottom / height).coerceIn(0f, 1f),
                )
            }
            TranslateStore.record("ocr lines=$lineCount blocks=${blocks.size}")
            blocks
        }

    /**
     * Two blocks belong to the same bubble when one sits right under the other, they overlap, and
     * the gap between them is a fraction of a line, not of a whole block: a tall block would
     * otherwise swallow the bubble below it.
     */
    private fun sameParagraph(previous: Area, next: Area): Boolean {
        val gap = next.top - previous.bottom
        val lineHeight = min(previous.lineHeight, next.lineHeight).coerceAtLeast(1f)
        if (gap < -lineHeight * 0.5f) return false
        if (gap > lineHeight * 0.6f) return false
        val overlap = min(previous.right, next.right) - max(previous.left, next.left)
        val narrower = min(previous.right - previous.left, next.right - next.left).coerceAtLeast(1f)
        return overlap / narrower > 0.25f
    }

    private data class Area(
        val text: String,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val lineHeight: Float,
    )
}
