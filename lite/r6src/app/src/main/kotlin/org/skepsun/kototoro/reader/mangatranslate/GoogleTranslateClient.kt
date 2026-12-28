package org.skepsun.kototoro.reader.mangatranslate

import android.text.Html
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject

/**
 * Keyless text translation with fallbacks, the same ladder Manga Flow uses: Google's gtx
 * endpoint first, then the mobile web page, then MyMemory. One endpoint going bad or getting
 * rate limited does not take the feature down with it.
 */
internal object GoogleTranslateClient {

    private const val USER_AGENT =
        "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) " +
            "Chrome/124.0.0.0 Mobile Safari/537.36"

    fun translate(client: OkHttpClient, text: String, source: String, target: String): String {
        if (text.isBlank()) return ""
        val trimmed = text.trim()
        for (attempt in attempts) {
            val result = runCatching { attempt(client, trimmed, source, target) }.getOrNull()
            val cleaned = result?.trim().orEmpty()
            if (cleaned.isNotEmpty() && cleaned != trimmed) return cleaned
        }
        return ""
    }

    private val attempts: List<(OkHttpClient, String, String, String) -> String> =
        listOf(::viaGtx, ::viaMobileWeb, ::viaMyMemory)

    private fun viaGtx(client: OkHttpClient, text: String, source: String, target: String): String {
        val url = "https://translate.googleapis.com/translate_a/single".toHttpUrl().newBuilder()
            .addQueryParameter("client", "gtx")
            .addQueryParameter("dt", "t")
            .addQueryParameter("sl", source.ifBlank { "auto" })
            .addQueryParameter("tl", target.ifBlank { "en" })
            .addQueryParameter("q", text)
            .build()
        val request = Request.Builder().url(url).header("User-Agent", USER_AGENT).build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) throw IllegalStateException("gtx HTTP ${response.code}")
            val root = JSONArray(body)
            val segments = root.optJSONArray(0) ?: return ""
            val sb = StringBuilder()
            for (i in 0 until segments.length()) {
                val segment = segments.optJSONArray(i) ?: continue
                val piece = segment.opt(0) as? String ?: continue
                sb.append(piece)
            }
            return sb.toString().trim()
        }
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

    private val RESULT_CONTAINER = Regex(
        "<div[^>]*class=\"result-container\"[^>]*>(.*?)</div>",
        RegexOption.DOT_MATCHES_ALL,
    )
}
