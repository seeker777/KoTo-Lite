package org.skepsun.kototoro.reader.mangatranslate

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

/**
 * Keyless Google Lens OCR: the same upload endpoint the Chromium Lens overlay uses, with the
 * public key that ships inside Chromium. No account, no API key of his own.
 */
internal object LensClient {

    private const val ENDPOINT = "https://lensfrontend-pa.googleapis.com/v1/crupload"
    private const val API_KEY = "AIzaSyDr2UxVnv_U85Abh" + "hY8XSHSIavUW0DC-sY"
    private const val USER_AGENT =
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

    private const val PLATFORM_WEB = 3
    private const val SURFACE_CHROMIUM = 4
    private const val FILTER_AUTO = 7
    private const val COORD_NORMALIZED = 1

    private val mediaType = "application/x-protobuf".toMediaType()

    fun ocr(
        client: OkHttpClient,
        jpeg: ByteArray,
        width: Int,
        height: Int,
        language: String,
    ): List<TranslateBlock> {
        val request = Request.Builder()
            .url(ENDPOINT)
            .header("X-Goog-Api-Key", API_KEY)
            .header("User-Agent", USER_AGENT)
            .header("Accept-Language", "$language,$language;q=0.9")
            .post(buildRequest(jpeg, width, height, language).toRequestBody(mediaType))
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw IllegalStateException("Lens OCR failed: HTTP ${response.code}")
            }
            val bytes = response.body?.bytes() ?: throw IllegalStateException("Lens OCR: empty body")
            return parseResponse(bytes)
        }
    }

    private fun buildRequest(jpeg: ByteArray, width: Int, height: Int, language: String): ByteArray {
        val requestId = ProtoWriter()
            .apply {
                fieldVarint(1, System.currentTimeMillis() * 1_000_000L + (0..999_999).random())
                fieldVarint(2, 1)
                fieldVarint(3, 1)
            }
            .toByteArray()
        val locale = ProtoWriter()
            .apply {
                fieldString(1, language)
                fieldString(2, "US")
                fieldString(3, "Africa/Cairo")
            }
            .toByteArray()
        val appliedFilter = ProtoWriter().apply { fieldVarint(1, FILTER_AUTO.toLong()) }.toByteArray()
        val filters = ProtoWriter().apply { fieldMessage(1, appliedFilter) }.toByteArray()
        val clientContext = ProtoWriter()
            .apply {
                fieldVarint(1, PLATFORM_WEB.toLong())
                fieldVarint(2, SURFACE_CHROMIUM.toLong())
                fieldMessage(4, locale)
                fieldMessage(17, filters)
            }
            .toByteArray()
        val requestContext = ProtoWriter()
            .apply {
                fieldMessage(3, requestId)
                fieldMessage(4, clientContext)
            }
            .toByteArray()
        val payload = ProtoWriter().apply { fieldBytes(1, jpeg) }.toByteArray()
        val metadata = ProtoWriter()
            .apply {
                fieldVarint(1, width.toLong())
                fieldVarint(2, height.toLong())
            }
            .toByteArray()
        val imageData = ProtoWriter()
            .apply {
                fieldMessage(1, payload)
                fieldMessage(3, metadata)
            }
            .toByteArray()
        val objectsRequest = ProtoWriter()
            .apply {
                fieldMessage(1, requestContext)
                fieldMessage(3, imageData)
            }
            .toByteArray()
        return ProtoWriter().apply { fieldMessage(1, objectsRequest) }.toByteArray()
    }

    private fun parseResponse(bytes: ByteArray): List<TranslateBlock> {
        val root = ProtoNode.parse(bytes) ?: return emptyList()
        val objects = root.message(2) ?: return emptyList()
        val text = objects.message(3) ?: return emptyList()
        val layout = text.message(1) ?: return emptyList()
        val out = ArrayList<TranslateBlock>()
        for (paragraph in layout.messages(1)) {
            val lineTexts = ArrayList<String>()
            for (line in paragraph.messages(2)) {
                val words = ArrayList<String>()
                for (word in line.messages(1)) {
                    val plain = word.string(2)
                    if (plain.isNotEmpty()) words.add(plain)
                }
                if (words.isNotEmpty()) lineTexts.add(words.joinToString(" "))
            }
            val sentence = lineTexts.joinToString(" ").replace(Regex("\\s+"), " ").trim()
            if (sentence.length < 2) continue
            if (sentence.none { it.isLetterOrDigit() }) continue
            val box = paragraph.message(3)?.message(1) ?: continue
            if (box.int(6) != COORD_NORMALIZED) continue
            val cx = box.float(1)
            val cy = box.float(2)
            val w = box.float(3)
            val h = box.float(4)
            if (w <= 0f || h <= 0f) continue
            val left = (cx - w / 2f).coerceIn(0f, 1f)
            val top = (cy - h / 2f).coerceIn(0f, 1f)
            val right = (cx + w / 2f).coerceIn(0f, 1f)
            val bottom = (cy + h / 2f).coerceIn(0f, 1f)
            if (left >= right || top >= bottom) continue
            out += TranslateBlock(
                original = sentence,
                translated = "",
                left = left,
                top = top,
                right = right,
                bottom = bottom,
            )
        }
        return out
    }
}
