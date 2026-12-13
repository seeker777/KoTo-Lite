package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextDirectionHeuristics
import android.text.TextPaint
import kotlin.math.max
import kotlin.math.min

/**
 * Paints the Arabic into the bubbles and hands back a finished page bitmap.
 *
 * Every rectangle arriving here is normalized to the page bitmap (0..1 on both axes), which is the
 * same bitmap this draws on, so the boxes and the text can never be in two different spaces.
 *
 * Two rules keep the page readable. Boxes that overlap or touch are merged into one before anything
 * is drawn, because two boxes over the same spot used to cover each other's text with an opaque
 * patch. And every patch is painted before every line of text, so a patch can never sit on top of a
 * translation. Text is never squeezed below [MIN_TEXT_SIZE], never broken inside a word, and a block
 * that cannot be laid out legibly is left as the original rather than drawn as dots.
 */
object TranslateRenderer {

    /** What was painted, so the reader can report it from the device. */
    data class Report(
        val pageWidth: Int,
        val pageHeight: Int,
        val drawn: Int,
        val total: Int,
        val lastLeft: Int,
        val lastTop: Int,
        val lastRight: Int,
        val lastBottom: Int,
        val lastTextSize: Float,
    )

    private class Group(val rect: RectF, val blocks: MutableList<TranslateBlock>) {
        /**
         * The group's text, in reading order. A block whose text is already in the group is dropped,
         * and a block that merely extends it replaces it, so one bubble can never read twice even
         * when two overlapping boxes carried the same line.
         */
        val text: String
            get() {
                val joined = StringBuilder()
                for (block in blocks.sortedWith(compareBy({ it.top }, { -it.right }))) {
                    val piece = block.translated.trim().replace(Regex("\\s+"), " ")
                    if (piece.isEmpty()) continue
                    val soFar = joined.toString()
                    if (soFar.isNotEmpty()) {
                        val plain = comparable(piece)
                        val seen = comparable(soFar)
                        if (plain.isEmpty()) continue
                        if (seen.contains(plain)) continue
                        if (plain.contains(seen)) joined.setLength(0)
                    }
                    if (joined.isNotEmpty()) joined.append(' ')
                    joined.append(piece)
                }
                return joined.toString().trim()
            }
    }

    /** Letters and digits only, so punctuation or diacritics cannot hide the same line twice. */
    private fun comparable(text: String): String = buildString(text.length) {
        for (ch in text.lowercase()) {
            if (ch.isLetterOrDigit()) append(ch)
        }
    }

    private class Placed(
        val layout: StaticLayout,
        val left: Float,
        val top: Float,
        val right: Float,
        val bottom: Float,
        val pad: Float,
        val size: Float,
    )

    fun render(
        source: Bitmap,
        blocks: List<TranslateBlock>,
        fillBackground: Boolean,
        typeface: Typeface = Typeface.create("sans-serif", Typeface.NORMAL),
        scale: Float = 1f,
    ): Pair<Bitmap, Report> {
        val output = source.copy(Bitmap.Config.ARGB_8888, true) ?: source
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
        }
        // Every patch first: a patch can then never cover a translation drawn before it.
        if (fillBackground) {
            for (item in placed) {
                val patchLeft = max(0f, item.left - item.pad * 0.5f)
                val patchTop = max(0f, item.top - item.pad * 0.5f)
                val patchRight = min(output.width.toFloat(), item.right + item.pad * 0.5f)
                val patchBottom = min(output.height.toFloat(), item.bottom + item.pad * 0.5f)
                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                canvas.drawRoundRect(patchLeft, patchTop, patchRight, patchBottom, radius, radius, background)
            }
        }
        var lastLeft = 0
        var lastTop = 0
        var lastRight = 0
        var lastBottom = 0
        var lastSize = 0f
        for (item in placed) {
            val boxHeight = item.bottom - item.top
            val offsetY = item.top + item.pad + max(0f, (boxHeight - 2 * item.pad - item.layout.height) / 2f)
            canvas.save()
            // The text stays inside its box, always.
            canvas.clipRect(item.left, item.top, item.right, item.bottom)
            canvas.translate(item.left + item.pad, offsetY)
            item.layout.draw(canvas)
            canvas.restore()
            lastLeft = item.left.toInt()
            lastTop = item.top.toInt()
            lastRight = item.right.toInt()
            lastBottom = item.bottom.toInt()
            lastSize = item.size
        }
        return output to Report(
            pageWidth = output.width,
            pageHeight = output.height,
            drawn = placed.size,
            total = groups.size,
            lastLeft = lastLeft,
            lastTop = lastTop,
            lastRight = lastRight,
            lastBottom = lastBottom,
            lastTextSize = lastSize,
        )
    }

    /**
     * Boxes that overlap or touch become one box with their texts joined, so two patches can never
     * be drawn over the same line. Chains are merged until nothing overlaps.
     */
    private fun merge(blocks: List<TranslateBlock>, pageWidth: Int, pageHeight: Int): List<Group> {
        val groups = ArrayList<Group>()
        for (block in blocks) {
            if (block.translated.isBlank()) continue
            val rect = RectF(
                block.left * pageWidth,
                block.top * pageHeight,
                block.right * pageWidth,
                block.bottom * pageHeight,
            )
            if (rect.width() < 12f || rect.height() < 12f) continue
            val touching = ArrayList<Group>()
            for (group in groups) {
                if (RectF.intersects(group.rect, rect)) touching += group
            }
            if (touching.isEmpty()) {
                groups += Group(rect, mutableListOf(block))
            } else {
                val first = touching.first()
                first.rect.union(rect)
                first.blocks += block
                for (other in touching.drop(1)) {
                    first.rect.union(other.rect)
                    first.blocks += other.blocks
                    groups.remove(other)
                }
            }
        }
        var changed = true
        while (changed) {
            changed = false
            outer@ for (i in groups.indices) {
                for (j in i + 1 until groups.size) {
                    if (RectF.intersects(groups[i].rect, groups[j].rect)) {
                        groups[i].rect.union(groups[j].rect)
                        groups[i].blocks += groups[j].blocks
                        groups.removeAt(j)
                        changed = true
                        break@outer
                    }
                }
            }
        }
        return groups
    }

    /**
     * Fits [text] inside [box] at the largest readable size: shrink first, keep the smallest
     * readable size and clip inside the box as the second resort, and give up only when even one
     * word cannot fit the width, because that is what turns Arabic into dots.
     */
    private fun layoutBlock(
        text: String,
        box: RectF,
        pad: Float,
        typeface: Typeface,
        scale: Float,
    ): Placed? {
        if (text.isBlank()) return null
        val boxWidth = box.width()
        val boxHeight = box.height()
        if (boxWidth < 8f || boxHeight < 8f) return null
        val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.BLACK
            // A font that carries Arabic: the platform sans-serif family, shaped by the platform.
            this.typeface = typeface
            isSubpixelText = true
        }
        val innerWidth = boxWidth - 2 * pad
        val innerHeight = boxHeight - 2 * pad
        if (innerWidth < 8f || innerHeight < 8f) return null
        val layoutWidth = innerWidth.toInt().coerceAtLeast(1)
        var size = min(innerHeight * 0.8f * scale, MAX_TEXT_SIZE).coerceAtLeast(MIN_TEXT_SIZE)
        var fallback: Placed? = null
        while (size >= MIN_TEXT_SIZE) {
            paint.textSize = size
            // A word that does not fit the width would be broken letter by letter: that is the dots.
            if (longestWordWidth(text, paint) <= innerWidth) {
                val layout = buildLayout(text, paint, layoutWidth)
                if (layout.height <= innerHeight) {
                    return place(layout, box, pad, size)
                }
                // The smallest readable size is kept and clipped to the box rather than shrinking on.
                if (size <= MIN_TEXT_SIZE + 0.5f) {
                    fallback = place(layout, box, pad, size)
                }
            } else if (size <= MIN_TEXT_SIZE + 0.5f) {
                return null
            }
            size -= max(1f, size * 0.06f)
        }
        return fallback
    }

    private fun place(layout: StaticLayout, box: RectF, pad: Float, size: Float): Placed = Placed(
        layout = layout,
        left = box.left,
        top = box.top,
        right = box.right,
        bottom = box.bottom,
        pad = pad,
        size = size,
    )

    private fun longestWordWidth(text: String, paint: TextPaint): Float {
        var longest = 0f
        for (word in text.split(' ', '\n', '\t')) {
            if (word.isEmpty()) continue
            val width = paint.measureText(word)
            if (width > longest) longest = width
        }
        return longest
    }

    private fun buildLayout(text: String, paint: TextPaint, width: Int): StaticLayout {
        val builder = StaticLayout.Builder.obtain(text, 0, text.length, paint, width)
            .setAlignment(Layout.Alignment.ALIGN_CENTER)
            .setTextDirection(TextDirectionHeuristics.RTL)
            .setIncludePad(false)
            // Room for the diacritics above and below the letters.
            .setLineSpacing(0f, 1.12f)
        builder.setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY)
        builder.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE)
        return builder.build()
    }

    /** The size range: below the minimum Arabic turns into dots, above the maximum it looks shouted. */
    private const val MIN_TEXT_SIZE = 12f
    private const val MAX_TEXT_SIZE = 44f
}
