package org.skepsun.kototoro.reader.mangatranslate

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

enum class AiProvider {
    GEMINI,
    OPENAI,
}

data class AiConfig(
    val provider: AiProvider,
    val model: String,
    val endpoint: String,
    val apiKey: String,
)

/**
 * Translates a whole page through the model the user brought a key for. One request per page, so a
 * page of ten bubbles is one call instead of ten, and the model sees the whole page for context.
 */
class AiTranslator {

    private val client = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .callTimeout(90, TimeUnit.SECONDS)
        .build()

    /** Returns one translation per input, in the same order. Throws on a failure the caller can report. */
    suspend fun translate(config: AiConfig, texts: List<String>): List<String> = withContext(Dispatchers.IO) {
        if (texts.isEmpty()) return@withContext emptyList()
        if (config.apiKey.isBlank()) throw IllegalStateException("no api key")
        // The same line twice in one prompt is what makes a model echo it back: ask once, map back.
        val unique = LinkedHashSet(texts).toList()
        val prompt = buildPrompt(unique)
        val raw = when (config.provider) {
            AiProvider.GEMINI -> callGemini(config, prompt)
            AiProvider.OPENAI -> callOpenAi(config, prompt)
        }
        val answers = parse(raw, unique.size)
        val byText = HashMap<String, String>(unique.size)
        unique.forEachIndexed { index, text -> byText[text] = answers[index] }
        texts.map { text -> byText[text].orEmpty() }
    }

    suspend fun translateOne(config: AiConfig, text: String): String =
        translate(config, listOf(text)).firstOrNull().orEmpty()

    private fun buildPrompt(texts: List<String>): String {
        val body = texts.mapIndexed { index, text -> "${index + 1}. $text" }.joinToString("\n")
        return "You translate a manga page from English into Arabic. Each numbered line is one " +
            "speech bubble: translate it as a single sentence, using the other lines as context for " +
            "the scene and the speaker. Write natural, readable Modern Standard Arabic that an " +
            "Egyptian reader is comfortable with. Keep the meaning, the tone and the exclamation " +
            "marks. Do not add notes, do not explain, do not merge or split lines. Answer with a " +
            "JSON array of strings only, one string per line, in the same order, exactly " +
            "${texts.size} items.\n\n$body"
    }

    private fun callGemini(config: AiConfig, prompt: String): String {
        val body = JSONObject()
            .put("contents", JSONArray().put(JSONObject().put("role", "user").put("parts", JSONArray().put(JSONObject().put("text", prompt)))))
            .put("generationConfig", JSONObject().put("temperature", 0.2).put("responseMimeType", "application/json"))
            .toString()
        val url = "https://generativelanguage.googleapis.com/v1beta/models/${config.model}:generateContent"
        val request = Request.Builder()
            .url(url)
            .addHeader("x-goog-api-key", config.apiKey)
            .post(body.toRequestBody(JSON))
            .build()
        val text = execute(request, retries = 2)
        val root = JSONObject(text)
        val candidates = root.optJSONArray("candidates") ?: throw IllegalStateException("no candidates")
        val content = candidates.optJSONObject(0)?.optJSONObject("content") ?: throw IllegalStateException("no content")
        val parts = content.optJSONArray("parts") ?: throw IllegalStateException("no parts")
        return buildString {
            for (i in 0 until parts.length()) {
                append(parts.optJSONObject(i)?.optString("text").orEmpty())
            }
        }
    }

    private fun callOpenAi(config: AiConfig, prompt: String): String {
        val body = JSONObject()
            .put("model", config.model)
            .put("temperature", 0.2)
            .put(
                "messages",
                JSONArray()
                    .put(JSONObject().put("role", "system").put("content", "You translate manga dialogue into Arabic. Answer with a JSON array of strings only."))
                    .put(JSONObject().put("role", "user").put("content", prompt)),
            )
            .toString()
        val request = Request.Builder()
            .url(config.endpoint)
            .addHeader("Authorization", "Bearer ${config.apiKey}")
            .post(body.toRequestBody(JSON))
            .build()
        val text = execute(request, retries = 2)
        val root = JSONObject(text)
        val choices = root.optJSONArray("choices") ?: throw IllegalStateException("no choices")
        val message = choices.optJSONObject(0)?.optJSONObject("message") ?: throw IllegalStateException("no message")
        return message.optString("content")
    }

    private fun execute(request: Request, retries: Int): String {
        var attempt = 0
        var lastError: Throwable? = null
        while (attempt <= retries) {
            attempt++
            try {
                client.newCall(request).execute().use { response ->
                    val body = response.body?.string().orEmpty()
                    if (response.isSuccessful) return body
                    if (response.code == 429 || response.code == 503) {
                        lastError = IllegalStateException("rate limited (${response.code})")
                        val wait = response.header("Retry-After")?.toLongOrNull()?.times(1000) ?: (1500L * attempt)
                        Thread.sleep(wait.coerceAtMost(8000L))
                        continue
                    }
                    throw IllegalStateException("http ${response.code}: ${body.take(180)}")
                }
            } catch (e: InterruptedException) {
                throw e
            } catch (e: Throwable) {
                lastError = e
                if (attempt > retries) break
                Thread.sleep(600L * attempt)
            }
        }
        throw lastError ?: IllegalStateException("translation failed")
    }

    private fun parse(raw: String, expected: Int): List<String> {
        val start = raw.indexOf('[')
        val end = raw.lastIndexOf(']')
        if (start >= 0 && end > start) {
            val array = runCatching { JSONArray(raw.substring(start, end + 1)) }.getOrNull()
            if (array != null) {
                val out = ArrayList<String>(array.length())
                for (i in 0 until array.length()) out.add(array.optString(i).trim())
                if (out.size == expected && out.none { it.isBlank() }) return out
            }
        }
        val lines = raw.lines().map { it.trim() }.filter { it.isNotEmpty() }
            .map { it.removePrefix("- ").substringAfter(". ", it.removePrefix("- ")).trim() }
        if (lines.size == expected) return lines
        throw IllegalStateException("unexpected answer shape")
    }

    private companion object {
        val JSON = "application/json; charset=utf-8".toMediaType()
    }
}
