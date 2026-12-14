package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import java.io.ByteArrayOutputStream
import java.util.concurrent.TimeUnit

/**
 * Cloud OCR through the keyless Google Lens upload endpoint. Kept behind [OcrEngine] so a build
 * can switch to it without touching the rest of the pipeline. Not used by default.
 */
class LensOcrEngine : OcrEngine {

    override val id: String = "lens"

    private val client = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(90, TimeUnit.SECONDS)
        .callTimeout(150, TimeUnit.SECONDS)
        .build()

    override suspend fun read(
        bitmap: Bitmap,
        language: String,
        priority: Boolean,
    ): List<TranslateBlock> =
        withContext(Dispatchers.IO) {
            val scaled = if (bitmap.width <= TARGET_WIDTH) {
                bitmap
            } else {
                val ratio = TARGET_WIDTH.toFloat() / bitmap.width
                Bitmap.createScaledBitmap(
                    bitmap,
                    TARGET_WIDTH,
                    (bitmap.height * ratio).toInt().coerceAtLeast(1),
                    true,
                )
            }
            try {
                val out = ByteArrayOutputStream()
                scaled.compress(Bitmap.CompressFormat.JPEG, 90, out)
                LensClient.ocr(client, out.toByteArray(), scaled.width, scaled.height, language)
            } finally {
                if (scaled !== bitmap) scaled.recycle()
            }
        }

    private companion object {
        const val TARGET_WIDTH = 1080
    }
}
