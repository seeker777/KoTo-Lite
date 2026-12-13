package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit
import kotlin.math.ceil

/**
 * Turns one page into translated bubbles: split tall webtoon strips into legible tiles, read each
 * tile with the configured [OcrEngine], then translate the bubbles through the keyless endpoint.
 */
class PageTranslationEngine(private val ocr: OcrEngine) {

    private val client = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .callTimeout(90, TimeUnit.SECONDS)
        .build()

    private val translateSemaphore = Semaphore(TRANSLATE_CONCURRENCY)

    /** Tiles of one page read side by side: two at a time keeps the memory of a long strip sane. */
    private val tilePermits = Semaphore(TILE_CONCURRENCY)

    /** Reads the page and returns its bubbles with the original text only. */
    suspend fun read(bitmap: Bitmap, source: String): List<TranslateBlock> =
        withContext(Dispatchers.IO) {
            val tiles = planTiles(bitmap.width, bitmap.height)
            // A tall strip is several tiles. Reading them one after another put the whole page's
            // OCR on one thread; two at a time halves that without piling up bitmaps.
            val lastError = java.util.concurrent.atomic.AtomicReference<Throwable?>(null)
            val anySucceeded = java.util.concurrent.atomic.AtomicBoolean(false)
            val results = coroutineScope {
                tiles.map { tile ->
                    async {
                        tilePermits.withPermit {
                            val fullPage = tile.y0 == 0 && tile.y1 == bitmap.height
                            val region = try {
                                if (fullPage) {
                                    bitmap
                                } else {
                                    Bitmap.createBitmap(bitmap, 0, tile.y0, bitmap.width, tile.y1 - tile.y0)
                                }
                            } catch (e: Exception) {
                                lastError.compareAndSet(null, e)
                                return@withPermit emptyList()
                            }
                            try {
                                val blocks = ocr.read(region, source)
                                anySucceeded.set(true)
                                mapToPage(blocks, tile, bitmap.height)
                            } catch (e: Exception) {
                                lastError.compareAndSet(null, e)
                                emptyList()
                            } finally {
                                if (region !== bitmap) region.recycle()
                            }
                        }
                    }
                }.awaitAll()
            }
            if (!anySucceeded.get()) {
                throw lastError.get() ?: IllegalStateException("could not read this page")
            }
            val collected = results.flatten()
            val readable = collected.filter { it.original.isNotBlank() }
            val grouped = groupBubbles(readable)
            if (grouped.size != readable.size) {
                TranslateStore.record("merged ${readable.size}->${grouped.size} bubbles")
            }
            grouped
        }

    /**
     * Joins the halves of a bubble a tile seam cut in two: they sit one right under the other,
     * overlap horizontally and leave a gap far smaller than a bubble. Blocks that already cover a
     * whole bubble are left alone, because separate bubbles keep a wider gap than this.
     */
    fun groupBubbles(blocks: List<TranslateBlock>): List<TranslateBlock> {
        if (blocks.size <= 1) return blocks
        val groups = ArrayList<MutableList<TranslateBlock>>()
        for (block in blocks.sortedWith(compareBy({ it.top }, { it.left }))) {
            val last = groups.lastOrNull()
            val previous = last?.lastOrNull()
            if (last != null && previous != null && joins(previous, block)) {
                last.add(block)
            } else {
                groups.add(mutableListOf(block))
            }
        }
        return groups.map { group ->
            if (group.size == 1) {
                group[0]
            } else {
                TranslateBlock(
                    original = group.joinToString(" ") { it.original }.replace(Regex("\\s+"), " ").trim(),
                    translated = "",
                    left = group.minOf { it.left },
                    top = group.minOf { it.top },
                    right = group.maxOf { it.right },
                    bottom = group.maxOf { it.bottom },
                )
            }
        }
    }

    private fun joins(previous: TranslateBlock, next: TranslateBlock): Boolean {
        val gap = next.top - previous.bottom
        val height = minOf(previous.height, next.height).coerceAtLeast(0.0001f)
        if (gap > height * 0.35f) return false
        if (gap < -height * 0.5f) return false
        val overlap = minOf(previous.right, next.right) - maxOf(previous.left, next.left)
        val narrower = minOf(previous.width, next.width).coerceAtLeast(0.0001f)
        return overlap / narrower > 0.35f
    }

    /** Fills the bubbles through the keyless translator. */
    suspend fun translateBlocks(
        blocks: List<TranslateBlock>,
        source: String,
        target: String,
    ): List<TranslateBlock> {
        val unique = dedupe(blocks)
        if (unique.isEmpty()) return emptyList()
        val translations = translateAll(unique.map { it.original }.distinct(), source, target)
        return unique.mapNotNull { block ->
            val translated = translations[block.original]?.takeIf { it.isNotBlank() }
                ?: return@mapNotNull null
            block.copy(translated = translated)
        }
    }

    suspend fun translate(bitmap: Bitmap, source: String, target: String): List<TranslateBlock> =
        translateBlocks(read(bitmap, source), source, target)

    private suspend fun translateAll(
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> = coroutineScope {
        texts.map { text ->
            async(Dispatchers.IO) {
                val translated = runCatching {
                    translateSemaphore.withPermit {
                        GoogleTranslateClient.translate(client, text, source, target)
                    }
                }.getOrNull()
                text to translated.orEmpty()
            }
        }.awaitAll().toMap()
    }

    private fun planTiles(width: Int, height: Int): List<Tile> {
        val scale = minOf(1f, TARGET_WIDTH.toFloat() / width)
        val scaledHeight = height * scale
        if (scaledHeight <= MAX_TILE_HEIGHT) return listOf(Tile(0, height))
        val count = ceil(scaledHeight / MAX_TILE_HEIGHT).toInt().coerceIn(1, MAX_TILES)
        val step = height / count
        val overlap = (step * TILE_OVERLAP).toInt()
        return (0 until count).map { i ->
            val y0 = (i * step - overlap).coerceAtLeast(0)
            val y1 = if (i == count - 1) height else ((i + 1) * step + overlap).coerceAtMost(height)
            Tile(y0, y1)
        }
    }

    private fun mapToPage(blocks: List<TranslateBlock>, tile: Tile, pageHeight: Int): List<TranslateBlock> {
        if (tile.y0 == 0 && tile.y1 == pageHeight) return blocks
        val span = (tile.y1 - tile.y0).toFloat()
        val height = pageHeight.toFloat()
        return blocks.map { block ->
            block.copy(
                top = (tile.y0 + block.top * span) / height,
                bottom = (tile.y0 + block.bottom * span) / height,
            )
        }
    }

    /**
     * Two tiles that overlap can report the same bubble twice. Keep the larger box once, so no
     * engine, and no renderer behind it, ever sees the same bubble as two boxes. Runs on the
     * recognised text, before anything is translated.
     */
    fun dedupe(blocks: List<TranslateBlock>): List<TranslateBlock> {
        if (blocks.size <= 1) return blocks
        val kept = ArrayList<TranslateBlock>(blocks.size)
        for (block in blocks.sortedByDescending { it.width * it.height }) {
            val duplicate = kept.any { other ->
                sameText(other.original, block.original) && overlaps(other, block)
            }
            if (!duplicate) kept.add(block)
        }
        return kept
    }

    private fun sameText(a: String, b: String): Boolean {
        val x = comparable(a)
        val y = comparable(b)
        if (x.isEmpty() || y.isEmpty()) return false
        return x == y || x.contains(y) || y.contains(x)
    }

    /**
     * Letters and digits only. Punctuation and diacritics differ between two reads of the same
     * bubble ("Disappear.." and "Disappear?"), and must not hide the duplicate.
     */
    private fun comparable(text: String): String = buildString(text.length) {
        for (ch in text.lowercase()) {
            if (ch.isLetterOrDigit()) append(ch)
        }
    }

    private fun overlaps(a: TranslateBlock, b: TranslateBlock): Boolean {
        val left = maxOf(a.left, b.left)
        val top = maxOf(a.top, b.top)
        val right = minOf(a.right, b.right)
        val bottom = minOf(a.bottom, b.bottom)
        if (left >= right || top >= bottom) return false
        val intersection = (right - left) * (bottom - top)
        val smaller = minOf(a.width * a.height, b.width * b.height)
        return smaller > 0f && intersection / smaller > 0.35f
    }

    private data class Tile(val y0: Int, val y1: Int)

    private companion object {
        const val TARGET_WIDTH = 1080
        const val MAX_TILE_HEIGHT = 1600f
        const val TILE_OVERLAP = 0.04f
        const val MAX_TILES = 20
        const val TRANSLATE_CONCURRENCY = 6

        /** Tiles of one page read at the same time. */
        const val TILE_CONCURRENCY = 2
    }
}
