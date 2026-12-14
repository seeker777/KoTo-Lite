package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap

/**
 * Text detection for one tile of a page. ML Kit is the default and runs on the device; the Lens
 * implementation stays available for a build that wants cloud OCR instead.
 */
interface OcrEngine {

    val id: String

    /**
     * @param priority a page the user is looking at: it takes a slot ahead of prefetched work.
     */
    suspend fun read(bitmap: Bitmap, language: String, priority: Boolean = false): List<TranslateBlock>
}
