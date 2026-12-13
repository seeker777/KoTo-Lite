package org.skepsun.kototoro.reader.mangatranslate

import android.text.Html
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject

/**
 * Keyless text translation with fallbacks, the same ladder Manga Flow uses: Google's gtx
 * endpoint first, then the mobile web page, then MyMemory. One endpoint going bad or getting
 * rate limited does not take the feature down with it.
 *
 * A page's bubbles go out together instead of one request each: gtx takes several `q` values in a
 * single call and returns every segment with its source text, so the answers are matched back by
 * text. Only when gtx refuses does the ladder run, and then it runs for the whole page rather than
 * bubble by bubble. Answers are remembered by text across the whole queue, because the same short
 * lines come back page after page.
 */
internal object GoogleTranslateClient {

    private const val USER_AGENT =
        "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) " +
            "Chrome/124.0.0.0 Mobile Safari/537.36"

    private const val BASE = "https://translate.googleapis.com/translate_a/single"

    /** How many bubbles, and how much text, one request may carry. */
    private const val TEXTS_PER_REQUEST = 20
    private const val CHARS_PER_REQUEST = 3000

    private const val CACHE_LIMIT = 4000
    private const val GTX_COOLDOWN_MS = 120_000L

    private val translations = object : LinkedHashMap<String, String>(256, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, String>?): Boolean =
            size > CACHE_LIMIT
    }
    private val cacheLock = Any()

    /** While gtx is refusing, a page does not pay for it bubble by bubble: it is skipped entirely. */
    @Volatile
    private var gtxBlockedUntil = 0L

    /** One page's bubbles, as few requests as the endpoint allows. */
    suspend fun translateBatch(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {
        val wanted = texts.map { it.trim() }.filter { it.isNotEmpty() }.distinct()
        if (wanted.isEmpty()) return emptyMap()
        val result = LinkedHashMap<String, String>()
        val missing = ArrayList<String>()
        for (text in wanted) {
            val hit = cached(source, target, text)
            if (hit != null) result[text] = hit else missing.add(text)
        }
        var pending: List<String> = missing
        if (pending.isNotEmpty() && System.currentTimeMillis() >= gtxBlockedUntil) {
            val fromGtx = withContext(Dispatchers.IO) {
                runCatching { gtxBatches(client, pending, source, target) }
                    .getOrElse { error ->
                        val message = error.message.orEmpty()
                        if (message.contains("HTTP 4") || message.contains("HTTP 5")) {
                            gtxBlockedUntil = System.currentTimeMillis() + GTX_COOLDOWN_MS
                            TranslateStore.record("translate: gtx set aside after $message")
                        }
                        emptyMap()
                    }
            }
            rememberAll(source, target, fromGtx, result)
            pending = pending.filter { it !in result }
        }
        if (pending.isNotEmpty()) {
            // The other two endpoints take one text per request, so they run side by side.
            rememberAll(source, target, fallback(client, pending, source, target), result)
        }
        return result
    }

    suspend fun translate(client: OkHttpClient, text: String, source: String, target: String): String {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return ""
        return translateBatch(client, listOf(trimmed), source, target)[trimmed].orEmpty()
    }

    private fun gtxBatches(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        var index = 0
        while (index < texts.size) {
            val chunk = ArrayList<String>()
            var chars = 0
            while (index < texts.size && chunk.size < TEXTS_PER_REQUEST) {
                val text = texts[index]
                if (chunk.isNotEmpty() && chars + text.length > CHARS_PER_REQUEST) break
                chunk.add(text)
                chars += text.length
                index++
            }
            val batch = viaGtx(client, chunk, source, target)
            if (batch.isEmpty() && chunk.size > 1) {
                TranslateStore.record("translate: gtx matched none of ${chunk.size}")
            }
            out.putAll(batch)
        }
        return out
    }

    private fun viaGtx(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {
        val url = BASE.toHttpUrl().newBuilder()
            .addQueryParameter("client", "gtx")
            .addQueryParameter("dt", "t")
            .addQueryParameter("sl", source.ifBlank { "auto" })
            .addQueryParameter("tl", target.ifBlank { "en" })
        for (text in texts) url.addQueryParameter("q", text)
        val request = Request.Builder().url(url.build()).header("User-Agent", USER_AGENT).build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) throw IllegalStateException("gtx HTTP ${response.code}")
            val segments = JSONArray(body).optJSONArray(0) ?: return emptyMap()
            val byOriginal = LinkedHashMap<String, String>()
            for (i in 0 until segments.length()) {
                val segment = segments.optJSONArray(i) ?: continue
                val piece = segment.opt(0) as? String ?: continue
                val original = (segment.opt(1) as? String)?.trim().orEmpty()
                byOriginal[original] = (byOriginal[original] ?: "") + piece
            }
            if (texts.size == 1) {
                // One text comes back split into its sentences: join them for that one text.
                val joined = byOriginal.values.joinToString("").trim()
                return if (joined.isEmpty()) emptyMap() else mapOf(texts[0] to joined)
            }
            return byOriginal
        }
    }

    private suspend fun fallback(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> = coroutineScope {
        val gtxAvailable = System.currentTimeMillis() >= gtxBlockedUntil
        texts.map { text ->
            async(Dispatchers.IO) {
                val single = if (gtxAvailable) {
                    runCatching { viaGtx(client, listOf(text), source, target)[text].orEmpty() }
                        .getOrNull().orEmpty()
                } else {
                    ""
                }
                val translated = single.ifEmpty {
                    runCatching { viaMobileWeb(client, text, source, target) }.getOrNull().orEmpty()
                }.ifEmpty {
                    runCatching { viaMyMemory(client, text, source, target) }.getOrNull().orEmpty()
                }
                text to translated
            }
        }.awaitAll().toMap()
    }

    private fun viaMobileWeb(client: OkHttpClient, text: String, source: String, target: String): String {
        val url = "https://translate.google.com/m".toHttpUrl().newBuilder()
            .addQueryParameter("sl", source.ifBlank { "auto" })
            .addQueryParameter("tl", target.ifBlank { "en" })
            .addQueryParameter("q", text)
            .build()
        val request = Request.Builder().url(url).header("User-Agent", USER_AGENT).build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) throw IllegalStateException("mobile web HTTP ${response.code}")
            val match = RESULT_CONTAINER.find(body) ?: return ""
            val raw = match.groupValues[1]
            return Html.fromHtml(raw, Html.FROM_HTML_MODE_LEGACY).toString().trim()
        }
    }

    private fun viaMyMemory(client: OkHttpClient, text: String, source: String, target: String): String {
        val url = "https://api.mymemory.translated.net/get".toHttpUrl().newBuilder()
            .addQueryParameter("q", text)
            .addQueryParameter("langpair", "${source.ifBlank { "en" }}|${target.ifBlank { "en" }}")
            .build()
        val request = Request.Builder().url(url).header("User-Agent", USER_AGENT).build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) throw IllegalStateException("mymemory HTTP ${response.code}")
            val root = JSONObject(body)
            val translated = root.optJSONObject("responseData")?.optString("translatedText").orEmpty()
            if (translated.contains("MYMEMORY WARNING", ignoreCase = true)) return ""
            if (translated.contains("QUOTA", ignoreCase = true)) return ""
            return translated.trim()
        }
    }

    private fun rememberAll(
        source: String,
        target: String,
        from: Map<String, String>,
        into: MutableMap<String, String>,
    ) {
        for ((text, translated) in from) {
            val cleaned = translated.trim()
            if (cleaned.isEmpty() || cleaned == text) continue
            into[text] = cleaned
            synchronized(cacheLock) { translations[cacheKey(source, target, text)] = cleaned }
        }
    }

    private fun cached(source: String, target: String, text: String): String? =
        synchronized(cacheLock) { translations[cacheKey(source, target, text)] }

    private fun cacheKey(source: String, target: String, text: String): String = "$source|$target|$text"

    private val RESULT_CONTAINER = Regex(
        "<div[^>]*class=\"result-container\"[^>]*>(.*?)</div>",
        RegexOption.DOT_MATCHES_ALL,
    )
}
