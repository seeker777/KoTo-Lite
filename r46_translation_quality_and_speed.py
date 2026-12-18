#!/usr/bin/env python3
"""KoTo Lite r46: better Arabic, faster pipeline, lighter startup.

Ahmed chose quality + speed and said leave Gemini whole-chapter alone
(it has a limit): chapter translation stays on the free Google path and
no extra AI calls are added anywhere.

Item 2 (his most important): bubbles reach the AI in reading order, not
size order; a much stricter prompt (Egyptian-leaning dialogue, name
spelling consistency, gender, OCR-error repair, SFX, fragments stay
fragments); previous page + series title as context in the same single
call; indexed {i,t} answers with a Gemini response schema so one bad
item no longer throws the whole page away; blank AI bubbles keep their
fast translation; short pages ("BOOM", "Run!") and short identity lines
(names, "OK") are no longer dropped; 4xx failures stop retrying and
burning quota. The AI cache tag moves to ai2 so cached AI pages
retranslate once with the new prompt; fast/pinned/CBZ keys untouched.

Item 3: re-tapping a finished chapter no longer extracts and rewrites
its whole CBZ, and archived pages from an older renderer count as done
instead of re-rendering forever without landing; OCR tiles are actually
downscaled to the planned 1080 width; the OCR gate no longer leaks
permits on cancellation; renderer font-fit binary-searches the same
candidate sizes; AI retry sleeps are cancellable and never sleep after
the final attempt. Hybrid double-render deliberately kept: the fast
page showing instantly is the feature.

Item 4: anime/novel extension managers are not initialized at startup
(three full package scans + receivers gone; Mihon untouched, extension
screens still load them on demand); SAF CBZ archives are cached
refcounted (max 3, 60s idle) instead of re-opened per page.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
AI = MT + 'AiTranslator.kt'
ENGINE = MT + 'PageTranslationEngine.kt'
GOOGLE = MT + 'GoogleTranslateClient.kt'
RENDERER = MT + 'TranslateRenderer.kt'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
HOLDER = MT + 'ReaderPageListHolder.kt'
MLKIT = MT + 'MlKitOcrEngine.kt'
READER_ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderActivity.kt'
BASE_APP = 'app/src/main/kotlin/org/skepsun/kototoro/core/BaseApp.kt'
ZIP = 'app/src/main/kotlin/org/skepsun/kototoro/core/util/ContentZipArchive.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r46: ' + message)
    sys.exit(1)


def read(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    write(path, text.replace(old, new))


def need(path, fragment):
    if fragment not in read(path):
        die('%s: missing %r' % (path, fragment))


def absent(path, fragment):
    if fragment in read(path):
        die('%s: still contains %r' % (path, fragment))


# ---------------------------------------------------------------- item 2: AI
rep(AI, '''import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext''',
    '''import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext''')

rep(AI, '''        .callTimeout(90, TimeUnit.SECONDS)
        .build()
''',
    '''        .callTimeout(90, TimeUnit.SECONDS)
        .build()

    /** Set when the chosen model rejects a response schema; plain JSON from then on. */
    @Volatile
    private var schemaRejected = false
''')

rep(AI, 'suspend fun translate(config: AiConfig, texts: List<String>): List<String> = withContext(Dispatchers.IO) {',
    '''suspend fun translate(
        config: AiConfig,
        texts: List<String>,
        context: List<Pair<String, String>> = emptyList(),
        title: String? = null,
    ): List<String> = withContext(Dispatchers.IO) {''')
rep(AI, 'val prompt = buildPrompt(unique)', 'val prompt = buildPrompt(unique, context, title)')
rep(AI, 'val answers = parse(raw, unique.size)', 'val answers = parse(raw, unique.size, unique)')

rep(AI, r'''    private fun buildPrompt(texts: List<String>): String {
        val body = texts.mapIndexed { index, text -> "${index + 1}. $text" }.joinToString("\n")
        return "You translate a manga page from English into Arabic. Each numbered line is one " +
            "speech bubble: translate it as a single sentence, using the other lines as context for " +
            "the scene and the speaker. Write natural, readable Modern Standard Arabic that an " +
            "Egyptian reader is comfortable with. Keep the meaning, the tone and the exclamation " +
            "marks. Do not add notes, do not explain, do not merge or split lines. Answer with a " +
            "JSON array of strings only, one string per line, in the same order, exactly " +
            "${texts.size} items.\n\n$body"
    }''',
    r'''    private fun buildPrompt(
        texts: List<String>,
        context: List<Pair<String, String>>,
        title: String?,
    ): String {
        val body = texts.mapIndexed { index, text ->
            "${index + 1}. ${JSONObject.quote(text.trim())}"
        }.joinToString("\n")
        val titleBlock = title?.trim()?.take(120)?.takeIf { it.isNotEmpty() }
            ?.let { "\nSeries title (context only): ${JSONObject.quote(it)}\n" } ?: ""
        val contextBlock = if (context.isEmpty()) "" else buildString {
            append("\nPrevious page (context only: do not translate or output it; reuse its ")
            append("Arabic spellings for names and terms):\n")
            for ((source, translated) in context.takeLast(8)) {
                append("- ").append(JSONObject.quote(source.trim().take(300)))
                if (translated.isNotBlank()) {
                    append(" => ").append(JSONObject.quote(translated.trim().take(300)))
                }
                append('\n')
            }
        }
        return "You translate one page of a manhwa/manga from English into Arabic for an " +
            "Egyptian reader. The numbered lines are speech bubbles, narration and sound " +
            "effects in reading order; use neighbouring lines and any previous-page context " +
            "to work out who speaks, to whom, their gender and tone, and what pronouns " +
            "refer to.\n" +
            "Rules:\n" +
            "- Translate meaning and intent, not word for word. Dialogue in simple, natural " +
            "Arabic close to everyday Egyptian speech (not stiff or classical, not heavy " +
            "slang); narration and system text in clear Modern Standard Arabic. Keep each " +
            "character's voice: formal, crude, childish, cold.\n" +
            "- Transliterate names of people, places, techniques, ranks and titles into " +
            "Arabic and spell each one the same way every time, reusing the previous page's " +
            "spelling when given. Do not translate what a name means. Keep numbers, levels, " +
            "stats and percentages exactly.\n" +
            "- Get Arabic gender and verb agreement right for speaker and listener; if it is " +
            "genuinely unknown, phrase it neutrally instead of guessing.\n" +
            "- Idioms, slang and swearing: use an Arabic equivalent of the same force; do " +
            "not soften, strengthen or add any.\n" +
            "- Keep ellipses, stutters, cut-off lines, ?! and stretched sounds (Aaaah, hmm, " +
            "tsk). Translate or transliterate sound effects and laughter naturally (BOOM " +
            "becomes بوم). ALL-CAPS is shouting or emphasis, not an acronym, unless it " +
            "really is one.\n" +
            "- The English is OCR: silently read through small errors (rn/m, l/I, dropped " +
            "punctuation) using context, but never invent facts, names or lines that are " +
            "not implied.\n" +
            "- A sentence may continue into the next bubble: translate each bubble as its " +
            "own fragment, in place. Do not merge or split bubbles, move words between " +
            "them, or add speaker names, notes, brackets or quotation marks.\n" +
            "- Short replies (Yes, No, What?, Hmm) must fit the exchange they answer.\n" +
            "- Arabic script only, except numbers and symbols. No line breaks inside an " +
            "item. Never return an empty item.\n" +
            "Answer with a JSON array only: exactly ${texts.size} objects, one per line, " +
            "like [{\"i\":1,\"t\":\"...\"}], where i is the line number and t its " +
            "translation.\n" +
            titleBlock + contextBlock + "\nLines:\n" + body
    }''')

rep(AI, r'''    private fun callGemini(config: AiConfig, prompt: String): String {
        val body = JSONObject()
            .put("contents", JSONArray().put(JSONObject().put("role", "user").put("parts", JSONArray().put(JSONObject().put("text", prompt)))))
            .put("generationConfig", JSONObject().put("temperature", 0.2).put("responseMimeType", "application/json"))
            .toString()''',
    r'''    private suspend fun callGemini(config: AiConfig, prompt: String): String {
        if (schemaRejected) return geminiText(config, prompt, withSchema = false)
        return try {
            geminiText(config, prompt, withSchema = true)
        } catch (e: IllegalStateException) {
            // A model that does not take a schema rejects the whole request. Remember that
            // for this process and ask again in plain JSON, rather than losing the AI page.
            if (e.message?.startsWith("http 400") != true) throw e
            schemaRejected = true
            TranslateStore.record("ai schema rejected, plain json from now on")
            geminiText(config, prompt, withSchema = false)
        }
    }

    private suspend fun geminiText(config: AiConfig, prompt: String, withSchema: Boolean): String {
        val generation = JSONObject().put("temperature", 0.2)
            .put("responseMimeType", "application/json")
        if (withSchema) {
            generation.put(
                "responseJsonSchema",
                JSONObject()
                    .put("type", "array")
                    .put(
                        "items",
                        JSONObject()
                            .put("type", "object")
                            .put(
                                "properties",
                                JSONObject()
                                    .put("i", JSONObject().put("type", "integer"))
                                    .put("t", JSONObject().put("type", "string")),
                            )
                            .put("required", JSONArray().put("i").put("t")),
                    ),
            )
        }
        val body = JSONObject()
            .put("contents", JSONArray().put(JSONObject().put("role", "user").put("parts", JSONArray().put(JSONObject().put("text", prompt)))))
            .put("generationConfig", generation)
            .toString()''')

rep(AI, 'private fun callOpenAi(config: AiConfig, prompt: String): String {',
    'private suspend fun callOpenAi(config: AiConfig, prompt: String): String {')
rep(AI, '"You translate manga dialogue into Arabic. Answer with a JSON array of strings only."',
    r'"You translate manga dialogue into Arabic. Answer with a JSON array of {\"i\":number,\"t\":string} objects only."')

# execute(): suspend + cancellable sleeps + no sleep after final attempt + no 4xx retries
rep(AI, 'private fun execute(request: Request, retries: Int): String {',
    'private suspend fun execute(request: Request, retries: Int): String {')
rep(AI, '''        while (attempt <= retries) {
            attempt++''',
    '''        while (attempt <= retries) {
            currentCoroutineContext().ensureActive()
            attempt++''')
rep(AI, '''                    if (response.code == 429 || response.code == 503) {
                        lastError = IllegalStateException("rate limited (${response.code})")
                        val wait = response.header("Retry-After")?.toLongOrNull()?.times(1000) ?: (1500L * attempt)
                        Thread.sleep(wait.coerceAtMost(8000L))
                        continue
                    }''',
    '''                    if (response.code == 429 || response.code == 503) {
                        lastError = IllegalStateException("rate limited (${response.code})")
                        if (attempt <= retries) {
                            val wait = response.header("Retry-After")?.toLongOrNull()?.times(1000)
                                ?: (1500L * attempt)
                            delay(wait.coerceIn(0L, 8000L))
                        }
                        continue
                    }''')
rep(AI, '''            } catch (e: InterruptedException) {
                throw e
            } catch (e: Throwable) {
                lastError = e
                if (attempt > retries) break
                Thread.sleep(600L * attempt)
            }''',
    '''            } catch (e: CancellationException) {
                throw e
            } catch (e: InterruptedException) {
                throw e
            } catch (e: IllegalStateException) {
                // A 4xx other than 429 (handled above) fails the same way three times:
                // do not spend the quota proving it.
                if (e.message?.startsWith("http 4") == true &&
                    e.message?.startsWith("http 408") != true
                ) throw e
                lastError = e
                if (attempt > retries) break
                delay(600L * attempt)
            } catch (e: Throwable) {
                lastError = e
                if (attempt > retries) break
                delay(600L * attempt)
            }''')

rep(AI, r'''    private fun parse(raw: String, expected: Int): List<String> {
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
    }''',
    r'''    private fun parse(raw: String, expected: Int, originals: List<String>): List<String> {
        val out = arrayOfNulls<String>(expected)
        fun put(index: Int, value: String) {
            if (index !in 0 until expected) return
            if (!out[index].isNullOrBlank()) return
            val cleaned = cleanAnswer(value, index, originals.getOrNull(index).orEmpty())
            if (cleaned.isNotBlank()) out[index] = cleaned
        }
        fun salvaged(): List<String>? {
            val filled = out.count { !it.isNullOrBlank() }
            // Half a page in the right bubbles beats throwing the whole answer away; less
            // than that is a shape we do not understand, and the fast page is safer.
            return if (filled * 2 >= expected) out.map { it.orEmpty() } else null
        }

        val start = raw.indexOf('[')
        val end = raw.lastIndexOf(']')
        if (start >= 0 && end > start) {
            val array = runCatching { JSONArray(raw.substring(start, end + 1)) }.getOrNull()
            if (array != null) {
                val indexed = ArrayList<Pair<Int, String>>()
                val sequential = ArrayList<String>()
                for (i in 0 until array.length()) {
                    val obj = array.optJSONObject(i)
                    if (obj == null) {
                        sequential.add(array.optString(i))
                        continue
                    }
                    var number = -1
                    for (key in listOf("i", "index", "id", "n")) {
                        if (obj.has(key)) {
                            number = obj.optInt(key, -1)
                            break
                        }
                    }
                    var text = ""
                    for (key in listOf("t", "translation", "text", "arabic", "value")) {
                        val candidate = obj.optString(key)
                        if (candidate.isNotBlank()) {
                            text = candidate
                            break
                        }
                    }
                    if (number > 0) indexed.add(number - 1 to text) else sequential.add(text)
                }
                if (indexed.isNotEmpty()) {
                    for ((index, text) in indexed) put(index, text)
                } else if (sequential.size == expected) {
                    sequential.forEachIndexed { index, text -> put(index, text) }
                } else if (sequential.count { it.isNotBlank() } == expected) {
                    // Extra blank items are padding, not a shift: the non-blank sequence
                    // is still one per bubble, in order.
                    sequential.filter { it.isNotBlank() }
                        .forEachIndexed { index, text -> put(index, text) }
                }
                // An unindexed array of the wrong length means bubbles were merged or
                // dropped somewhere unknown; alignment cannot be trusted, so it is not
                // salvaged (the caller keeps the fast page instead).
                salvaged()?.let { return it }
            }
        }

        // Plain numbered lines: the shape a model falls back to when it ignores the JSON ask.
        val numbered = ArrayList<Pair<Int, String>>()
        val plain = ArrayList<String>()
        for (line in raw.lines()) {
            val trimmed = line.trim().trim('`').trim()
            if (trimmed.isEmpty() || trimmed == "[" || trimmed == "]") continue
            if (trimmed.startsWith("{") || trimmed.startsWith("\"")) continue
            val match = NUMBERED_LINE.matchEntire(trimmed)
            if (match != null) {
                numbered.add(match.groupValues[1].toInt() - 1 to match.groupValues[2])
            } else {
                plain.add(trimmed.removePrefix("- ").removePrefix("* ").trim())
            }
        }
        if (numbered.isNotEmpty() && plain.isEmpty()) {
            for ((index, text) in numbered) put(index, text)
        } else if (plain.size == expected && numbered.isEmpty()) {
            plain.forEachIndexed { index, text -> put(index, text) }
        }
        return salvaged() ?: throw IllegalStateException("unexpected answer shape")
    }

    private fun cleanAnswer(value: String, index: Int, original: String): String {
        var text = value.trim().replace(Regex("\\s+"), " ")
        if (text.startsWith("{") || text.startsWith("[")) return ""
        if (text.length > 4 && text.startsWith("**") && text.endsWith("**")) {
            text = text.substring(2, text.length - 2).trim()
        }
        if (text.length > 2 && ((text.first() == '"' && text.last() == '"') ||
                (text.first() == '«' && text.last() == '»'))
        ) {
            text = text.substring(1, text.length - 1).trim()
        }
        text = text.replace(Regex("^${index + 1}\\s*[.)\\-:]\\s+"), "")
        val source = original.trim()
        if (source.isNotEmpty() && text.equals(source, ignoreCase = true) &&
            source.split(Regex("\\s+")).size > 3
        ) return ""
        // English prose back is not a translation; numbers and symbols alone are fine.
        if (source.any { it.isLetter() } && text.any { it.isLetter() } &&
            text.none { it in '؀'..'ۿ' }
        ) return ""
        return text
    }''')

rep(AI, '''    private companion object {
        val JSON = "application/json; charset=utf-8".toMediaType()''',
    r'''    private companion object {
        val JSON = "application/json; charset=utf-8".toMediaType()
        val NUMBERED_LINE = Regex("""^(\d{1,3})\s*[.)\-:]\s+(.*)$""")''')

# ------------------------------------------------- item 2/3: engine + Google
rep(ENGINE, '''import kotlinx.coroutines.Dispatchers''',
    '''import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers''')
rep(ENGINE, 'import kotlin.math.ceil',
    '''import kotlin.math.ceil
import kotlin.math.roundToInt''')

rep(ENGINE, '''                            } catch (e: Exception) {
                                lastError.compareAndSet(null, e)
                                return@withPermit emptyList()
                            }
                            try {
                                val blocks = ocr.read(region, source, priority)
                                anySucceeded.set(true)
                                mapToPage(blocks, tile, bitmap.height)
                            } catch (e: Exception) {
                                lastError.compareAndSet(null, e)
                                emptyList()
                            } finally {
                                if (region !== bitmap) region.recycle()
                            }''',
    '''                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Exception) {
                                lastError.compareAndSet(null, e)
                                return@withPermit emptyList()
                            }
                            var scaled: Bitmap? = null
                            try {
                                // Tiles are planned for a 1080-wide page; hand OCR that page,
                                // not the native-width one. Boxes come back normalised, so
                                // the mapping to the page does not change.
                                val input = if (region.width <= TARGET_WIDTH) {
                                    region
                                } else {
                                    Bitmap.createScaledBitmap(
                                        region,
                                        TARGET_WIDTH,
                                        (region.height.toFloat() * TARGET_WIDTH / region.width)
                                            .roundToInt().coerceAtLeast(1),
                                        true,
                                    ).also { scaled = it }
                                }
                                val blocks = ocr.read(input, source, priority)
                                anySucceeded.set(true)
                                mapToPage(blocks, tile, bitmap.height)
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Exception) {
                                lastError.compareAndSet(null, e)
                                emptyList()
                            } finally {
                                scaled?.takeIf { it !== region }?.recycle()
                                if (region !== bitmap) region.recycle()
                            }''')

rep(ENGINE, '''        val translations = translateAll(unique.map { it.original }.distinct(), source, target)
        return unique.mapNotNull { block ->
            val translated = translations[block.original]?.takeIf { it.isNotBlank() }''',
    '''        val translations = translateAll(unique.map { it.original.trim() }.distinct(), source, target)
        return unique.mapNotNull { block ->
            val translated = translations[block.original.trim()]?.takeIf { it.isNotBlank() }''')

rep(ENGINE, '''            if (!duplicate) kept.add(block)
        }
        return kept
    }''',
    '''            if (!duplicate) kept.add(block)
        }
        // Reading order, not size order: the AI prompt (and everything downstream) sees the
        // bubbles in the sequence they are spoken.
        return kept.sortedWith(compareBy({ it.top }, { it.left }))
    }''')

rep(ENGINE, '''        val x = comparable(a)
        val y = comparable(b)
        if (x.isEmpty() || y.isEmpty()) return false
        return x == y || x.contains(y) || y.contains(x)''',
    '''        val x = comparable(a)
        val y = comparable(b)
        if (x.isEmpty() || y.isEmpty()) return false
        val shorter = minOf(x.length, y.length)
        val longer = maxOf(x.length, y.length)
        // Containment only counts for a genuinely truncated re-read of the same bubble.
        // Without the floor, a short distinct bubble ("No") overlapping a big box that merely
        // contains those letters is eaten as a duplicate.
        return x == y || (shorter >= 8 && shorter * 100 >= longer * 55 &&
            (x.contains(y) || y.contains(x)))''')

rep(GOOGLE, '''        for ((text, translated) in from) {
            val cleaned = translated.trim()
            if (cleaned.isEmpty() || cleaned == text) continue
            into[text] = cleaned
            synchronized(cacheLock) { translations[cacheKey(source, target, text)] = cleaned }
        }''',
    r'''        for ((text, translated) in from) {
            val cleaned = translated.trim()
            if (cleaned.isEmpty()) continue
            // A name, "OK", a number or an SFX that comes back unchanged is the translation;
            // dropping it dropped the bubble. A whole unchanged sentence is a failure and
            // stays dropped. Identity answers are not cached, so a transient failure cannot
            // poison the session cache for that word.
            if (cleaned == text && text.split(Regex("\\s+")).size > 3) continue
            into[text] = cleaned
            if (cleaned != text) {
                synchronized(cacheLock) { translations[cacheKey(source, target, text)] = cleaned }
            }
        }''')

# ------------------------------------------------------- item 2/3: renderer
rep(RENDERER, '''                        if (plain.isEmpty()) continue
                        if (seen.contains(plain)) continue
                        if (plain.contains(seen)) joined.setLength(0)''',
    '''                        if (plain.isEmpty()) continue
                        // Containment only dedupes a substantial piece; a short distinct
                        // reply inside a merged group must not be eaten by a longer
                        // line that merely contains those letters.
                        if (plain.length >= 4 && seen.contains(plain)) continue
                        if (seen.length >= 4 && plain.contains(seen)) joined.setLength(0)''')

rep(RENDERER, '''        val layoutWidth = innerWidth.toInt().coerceAtLeast(1)
        var size = min(innerHeight * 0.8f * scale, MAX_TEXT_SIZE).coerceAtLeast(MIN_TEXT_SIZE)
        var fallback: Placed? = null
        while (size >= MIN_TEXT_SIZE) {
            paint.textSize = size
            // A word that does not fit the width would be broken letter by letter: that is the dots.
            if (longestWordWidth(text, paint) <= innerWidth) {
                val layout = buildLayout(text, paint, layoutWidth)
                if (layout.height <= innerHeight) {
                    return place(layout, box, pad, size, fillColor)
                }
                // The smallest readable size is kept and clipped to the box rather than shrinking on.
                if (size <= MIN_TEXT_SIZE + 0.5f) {
                    fallback = place(layout, box, pad, size, fillColor)
                }
            } else if (size <= MIN_TEXT_SIZE + 0.5f) {
                return null
            }
            size -= max(1f, size * 0.06f)
        }
        return fallback
    }''',
    '''        val layoutWidth = innerWidth.toInt().coerceAtLeast(1)
        // The same sizes the old shrink loop tried, largest first; binary search over them
        // instead of walking down one layout at a time.
        val candidates = ArrayList<Float>()
        var candidate = min(innerHeight * 0.8f * scale, MAX_TEXT_SIZE).coerceAtLeast(MIN_TEXT_SIZE)
        while (candidate >= MIN_TEXT_SIZE) {
            candidates += candidate
            candidate -= max(1f, candidate * 0.06f)
        }
        val words = text.split(' ', '\\n', '\\t').filter { it.isNotEmpty() }
        val layouts = arrayOfNulls<StaticLayout>(candidates.size)
        val probed = BooleanArray(candidates.size)
        val fits = BooleanArray(candidates.size)
        fun probe(index: Int): Boolean {
            if (probed[index]) return fits[index]
            probed[index] = true
            paint.textSize = candidates[index]
            // A word that does not fit the width would be broken letter by letter: that is the dots.
            if (words.any { paint.measureText(it) > innerWidth }) return false
            val layout = buildLayout(text, paint, layoutWidth)
            layouts[index] = layout
            fits[index] = layout.height <= innerHeight
            return fits[index]
        }
        var low = 0
        var high = candidates.lastIndex
        var answer = -1
        while (low <= high) {
            val mid = (low + high) / 2
            if (probe(mid)) {
                answer = mid
                high = mid - 1
            } else {
                low = mid + 1
            }
        }
        if (answer >= 0) {
            return place(layouts[answer]!!, box, pad, candidates[answer], fillColor)
        }
        // The smallest readable size is kept and clipped to the box rather than shrinking on;
        // a word too wide even there gives up, exactly as the shrink loop did.
        val last = candidates.lastIndex
        if (candidates[last] <= MIN_TEXT_SIZE + 0.5f) {
            probe(last)
            layouts[last]?.let { return place(it, box, pad, candidates[last], fillColor) }
        }
        return null
    }''')

rep(RENDERER, '''    private fun longestWordWidth(text: String, paint: TextPaint): Float {
        var longest = 0f
        for (word in text.split(' ', '\\n', '\\t')) {
            if (word.isEmpty()) continue
            val width = paint.measureText(word)
            if (width > longest) longest = width
        }
        return longest
    }

''', '')

# ------------------------------------------------------------ item 2: runner
rep(RUNNER, '''    private fun aiTag(config: AiConfig): String = "ai:${config.provider.name.lowercase()}:${config.model}"''',
    '''    // ai2: the prompt and bubble order changed in r46, so a cached AI page retranslates
    // once on revisit instead of keeping the old quality forever. Fast/pinned keys stay.
    private fun aiTag(config: AiConfig): String = "ai2:${config.provider.name.lowercase()}:${config.model}"

    /**
     * The previous page of this chapter, if it is already translated, as context for the AI
     * call: scene continuity and, when the previous page went through the AI itself, the Arabic
     * spellings of names to reuse. A fast-only previous page contributes its English only, so
     * Google's name spellings are not propagated. No extra request: this reads the disk cache.
     */
    private fun previousContext(
        context: Context,
        page: ContentPage,
        config: AiConfig,
        overlay: Boolean,
    ): List<Pair<String, String>> {
        val pages = ReaderPageListHolder.pages
        val index = pages.indexOfFirst { it.id == page.id }
        if (index <= 0) return emptyList()
        val chapterId = pages[index].chapterId
        val previous = (index - 1 downTo 0).firstOrNull {
            !pages[it].isChapterBreak && pages[it].chapterId == chapterId
        } ?: return emptyList()
        val store = cache(context)
        val previousId = pages[previous].id
        val aiBlocks = store.read(store.key(previousId, overlay, aiTag(config)))?.first
            ?: store.read(store.key(previousId, !overlay, aiTag(config)))?.first
        if (aiBlocks != null) {
            return aiBlocks.sortedWith(compareBy({ it.top }, { it.left }))
                .takeLast(8)
                .map { it.original to it.translated }
        }
        val fastBlocks = store.read(store.key(previousId, overlay, FAST_TAG))?.first
            ?: store.read(store.key(previousId, !overlay, FAST_TAG))?.first
        return fastBlocks?.sortedWith(compareBy({ it.top }, { it.left }))
            ?.takeLast(8)
            ?.map { it.original to "" }
            ?: emptyList()
    }''')

rep(RUNNER, '''                if (mode != TranslateEngine.AI) {''',
    '''                var fastByOriginal: Map<String, String> = emptyMap()
                if (mode != TranslateEngine.AI) {''')
rep(RUNNER, '''                    if (fastBlocks.isEmpty()) throw IllegalStateException("no text found on this page")''',
    '''                    if (fastBlocks.isEmpty()) throw IllegalStateException("no text found on this page")
                    fastByOriginal = fastBlocks.associate { it.original to it.translated }''')
rep(RUNNER, '''                        ai.translate(config, blocks.map { it.original }).also {''',
    '''                        ai.translate(
                            config,
                            blocks.map { it.original },
                            previousContext(context, page, config, overlay),
                            ReaderPageListHolder.mangaTitle,
                        ).also {''')
rep(RUNNER, '''                    val aiBlocks = blocks.mapIndexedNotNull { index, block ->
                        val text = translated.getOrNull(index)?.trim().orEmpty()
                        if (text.isBlank()) null else block.copy(translated = text)
                    }''',
    '''                    val aiBlocks = blocks.mapIndexedNotNull { index, block ->
                        val text = translated.getOrNull(index)?.trim().orEmpty()
                        // A bubble the AI left blank keeps its fast translation instead of
                        // reverting to English when the AI page replaces the fast one.
                        val merged = text.ifBlank { fastByOriginal[block.original].orEmpty() }
                        if (merged.isBlank()) null else block.copy(translated = merged)
                    }''')
rep(RUNNER, 'private const val MIN_OCR_LETTERS = 5', 'private const val MIN_OCR_LETTERS = 2')

rep(HOLDER, '''object ReaderPageListHolder {
    @Volatile
    var pages: List<ReaderPage> = emptyList()
}''',
    '''object ReaderPageListHolder {
    @Volatile
    var pages: List<ReaderPage> = emptyList()

    /** Series title of the open chapter, for translation context only. */
    @Volatile
    var mangaTitle: String? = null
}''')

rep(READER_ACTIVITY, '        title = uiState?.mangaName ?: getString(R.string.loading_)',
    '''        title = uiState?.mangaName ?: getString(R.string.loading_)
        org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.mangaTitle =
            uiState?.mangaName''')

# ---------------------------------------------- item 3: cache + chapter re-tap
rep(CACHE, '''    fun isArchivedKey(key: String): Boolean = archive.chapterOfKey(key) != null''',
    '''    fun isArchivedKey(key: String): Boolean = archive.chapterOfKey(key) != null

    /** Whether a finished chapter's archive holds both halves of this page. */
    fun isArchivedComplete(key: String): Boolean {
        val chapterId = archive.chapterOfKey(key) ?: return false
        val entries = archive.entries(chapterId)
        return "$key.jpg" in entries && "$key.json" in entries
    }

    /**
     * Whether this page needs no work in a chapter run. A page inside a finished chapter's
     * archive counts as done whatever renderer drew it: re-rendering archived pages on a
     * re-tap was a full chapter of work that never landed in the archive. Only loose pages
     * are redrawn when the renderer or the style changes.
     */
    fun hasCurrentPage(key: String): Boolean {
        if (isArchivedComplete(key)) return true
        val known = storeNames()
        if ("$key.jpg" !in known || "$key.json" !in known) return false
        return isRenderCurrent(key)
    }''')

rep(CACHE, '''    fun packChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
    ): Boolean {
        val pages = manifest(chapterId).orEmpty()
        if (pages.isEmpty() && !archive.isArchived(chapterId)) return false
        var staged = archive.stageArchived(chapterId)
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, FAST_ENGINE)
                val dir = if (File(pinnedRoot, "$key.jpg").isFile) pinnedRoot else scratchRoot
                val picture = File(dir, "$key.jpg")
                if (!picture.isFile) continue
                if (archive.stagePage(chapterId, key, picture, File(dir, "$key.json"))) staged++
            }
        }
        if (staged == 0) {''',
    '''    fun packChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
        pageIds: List<Long> = emptyList(),
    ): Boolean {
        val pages = manifest(chapterId).orEmpty().ifEmpty { pageIds }
        if (pages.isEmpty() && !archive.isArchived(chapterId)) return false
        // Loose pages the archive does not already hold complete. A loose copy of an archived
        // page (an old original, a scratch redraw) is not new work and must not trigger a
        // rewrite of the whole CBZ; an incomplete archived page with a loose copy is a repair.
        val loose = ArrayList<Triple<String, File, File>>()
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, FAST_ENGINE)
                if (isArchivedComplete(key)) continue
                val dir = if (File(pinnedRoot, "$key.jpg").isFile) pinnedRoot else scratchRoot
                val picture = File(dir, "$key.jpg")
                if (picture.isFile) loose += Triple(key, picture, File(dir, "$key.json"))
            }
        }
        if (loose.isEmpty()) {
            if (!archive.isArchived(chapterId)) {
                TranslateStore.record("pack chapter=$chapterId nothing staged pages=${pages.size}")
                return false
            }
            // Already packed: only old leftovers (loose duplicates, markers) may need dropping.
            val hasMarkers = File(pinnedRoot, "pages-$chapterId.txt").isFile ||
                File(pinnedRoot, "chapter-$chapterId.done").isFile
            val hasDuplicates = archive.storedKeys(chapterId).any {
                File(pinnedRoot, "$it.jpg").isFile || File(pinnedRoot, "$it.json").isFile
            }
            if (!hasMarkers && !hasDuplicates) return true
            return cleanupArchivedChapter(chapterId, pages)
        }
        var staged = archive.stageArchived(chapterId)
        var stagedNew = 0
        for ((key, picture, blocks) in loose) {
            if (archive.stagePage(chapterId, key, picture, blocks)) stagedNew++
        }
        staged += stagedNew
        if (stagedNew == 0) {''')

rep(CACHE, 'const val RENDER_VERSION = 6', 'const val RENDER_VERSION = 7')

rep(RUNNER, '''        val cachedKey = store.key(page.id, overlay, FAST_TAG)
        val cached = store.read(cachedKey)
        if (cached != null && store.isRenderCurrent(cachedKey)) {
            if (pinned) store.promote(cachedKey)
            hydrate(context, page.id)
            preloaded?.let { if (!it.isRecycled) it.recycle() }
            return PageOutcome.DONE
        }
        // A page translated by an older renderer keeps its translation: only the drawing is redone.
        val reuse = cached?.first''',
    '''        val cachedKey = store.key(page.id, overlay, FAST_TAG)
        if (store.hasCurrentPage(cachedKey)) {
            if (pinned) store.promote(cachedKey)
            hydrate(context, page.id)
            preloaded?.let { if (!it.isRecycled) it.recycle() }
            return PageOutcome.DONE
        }
        // A page translated by an older renderer keeps its translation: only the drawing is redone.
        val reuse = store.read(cachedKey)?.first''')

rep(RUNNER, '            chapterStore.read(key) == null || !chapterStore.isRenderCurrent(key)',
    '            !chapterStore.hasCurrentPage(key)')
rep(RUNNER, 'runCatching { chapterStore.packChapter(mangaTitle, chapterId, chapterNo, chapterName) }',
    'runCatching { chapterStore.packChapter(mangaTitle, chapterId, chapterNo, chapterName, pages.map { it.id }) }')
rep(RUNNER, 'cache(context).packChapter(mangaTitle, chapterId, chapterNo, chapterName)',
    'cache(context).packChapter(mangaTitle, chapterId, chapterNo, chapterName, pages.map { it.id })')

# ------------------------------------------------------- item 3: OCR gate fix
rep(MLKIT, '''import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext''',
    '''import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext''')

rep(MLKIT, '''    private class PriorityGate(permits: Int) {

        private val mutex = Mutex()
        private var free = permits
        private val waiting = ArrayDeque<Pair<Boolean, CompletableDeferred<Unit>>>()

        suspend fun acquire(priority: Boolean) {
            val waiter = CompletableDeferred<Unit>()
            val immediate = mutex.withLock {
                if (free > 0 && waiting.isEmpty()) {
                    free--
                    true
                } else {
                    if (priority) {
                        val index = waiting.indexOfFirst { !it.first }
                        if (index < 0) {
                            waiting.addLast(true to waiter)
                        } else {
                            waiting.add(index, true to waiter)
                        }
                    } else {
                        waiting.addLast(false to waiter)
                    }
                    false
                }
            }
            if (!immediate) waiter.await()
        }

        suspend fun release() {
            mutex.withLock {
                val next = waiting.removeFirstOrNull()
                if (next == null) free++ else next.second.complete(Unit)
            }
        }
    }''',
    '''    private class PriorityGate(permits: Int) {

        private val lock = Any()
        private var free = permits
        private val waiting = ArrayDeque<Pair<Boolean, CompletableDeferred<Unit>>>()

        suspend fun acquire(priority: Boolean) {
            val waiter = CompletableDeferred<Unit>()
            val immediate = synchronized(lock) {
                if (free > 0 && waiting.isEmpty()) {
                    free--
                    true
                } else {
                    if (priority) {
                        val index = waiting.indexOfFirst { !it.first }
                        if (index < 0) {
                            waiting.addLast(true to waiter)
                        } else {
                            waiting.add(index, true to waiter)
                        }
                    } else {
                        waiting.addLast(false to waiter)
                    }
                    false
                }
            }
            if (immediate) return
            try {
                waiter.await()
            } catch (e: CancellationException) {
                // Either still queued (take ourselves out) or already granted the permit
                // by a release that raced the cancellation (pass it on). Never keep it:
                // a leaked permit permanently shrinks OCR concurrency.
                val granted = synchronized(lock) { !waiting.removeAll { it.second === waiter } }
                if (granted) release()
                throw e
            }
        }

        /** Not suspending: it runs in a finally, including of a cancelled page. */
        fun release() {
            synchronized(lock) {
                while (true) {
                    val next = waiting.removeFirstOrNull()
                    if (next == null) {
                        free++
                        return
                    }
                    if (next.second.complete(Unit)) return
                }
            }
        }
    }''')

# ------------------------------------------------------------ item 4a: BaseApp
rep(BASE_APP, '''            try {
                entryPoint.aniyomiExtensionManager().initialize()
            } catch (e: Throwable) {
                e.printStackTrace()
            }
            try {
                entryPoint.ireaderExtensionManager().initialize()
            } catch (e: Throwable) {
                e.printStackTrace()
            }
            try {
                entryPoint.tsundokuExtensionManager().initialize()
            } catch (e: Throwable) {
                e.printStackTrace()
            }
''',
    '''            // KoTo Lite is manga-only: the Aniyomi (anime), iReader and Tsundoku
            // (novel) managers are not initialized at startup. Each initialize()
            // rescans every installed package and registers a package-change
            // receiver that rescans on any app install; three of those scans
            // competed with the Mihon scan the reader actually waits for.
            // Their sources cannot be opened in this build (no video player or
            // novel reader, browse tabs are manga-only), and the extension
            // management screens still load them on demand via loadExtensions().
''')

# ------------------------------------------------- item 4b: CBZ archive cache
rep(ZIP, '''import android.net.Uri
import android.os.ParcelFileDescriptor''',
    '''import android.net.Uri
import android.os.ParcelFileDescriptor
import android.os.SystemClock''')
rep(ZIP, '''import java.nio.channels.FileChannel
import java.util.zip.ZipInputStream''',
    '''import java.nio.channels.FileChannel
import java.util.concurrent.atomic.AtomicBoolean
import java.util.zip.ZipInputStream''')

rep(ZIP, '''    override fun close() {
        runCatching { channel.close() }
        runCatching { descriptor.close() }
    }''',
    '''    override fun close() {
        runCatching { channel.close() }
        runCatching { descriptor.close() }
    }

    private val initialSizeBytes: Long = runCatching { channel.size() }.getOrDefault(-1L)

    /** True when the document changed size since open: it was rewritten under this archive. */
    internal fun hasChangedSize(): Boolean =
        runCatching { channel.size() }.getOrDefault(-1L) != initialSizeBytes''')

rep(ZIP, '''        private val ARCHIVE_PATH = "/archive".toPath()''',
    '''        private val ARCHIVE_PATH = "/archive".toPath()

        // KoTo Lite r46: reading a SAF CBZ opened the archive (provider IPC +
        // central-directory parse) for every page, several times per page.
        // Keep the last few archives open, refcounted so an archive is never
        // closed under a live entry stream, and drop one after a minute idle
        // or when the document changed size (rewritten under the same URI).
        private const val MAX_CACHED_ARCHIVES = 3
        private const val CACHED_ARCHIVE_IDLE_MS = 60_000L

        private class CachedArchive(val archive: ContentZipArchive) {
            var refs = 0
            var retired = false
            var lastUsedMs = SystemClock.elapsedRealtime()
        }

        private val cacheLock = Any()
        private val archiveCache = LinkedHashMap<String, CachedArchive>(16, 0.75f, true)

        @Blocking
        private fun acquireCached(resolver: ContentResolver, underlyingUri: Uri): CachedArchive? {
            val key = underlyingUri.toString()
            synchronized(cacheLock) {
                val now = SystemClock.elapsedRealtime()
                val iterator = archiveCache.entries.iterator()
                while (iterator.hasNext()) {
                    val cached = iterator.next().value
                    if (cached.refs == 0 && now - cached.lastUsedMs > CACHED_ARCHIVE_IDLE_MS) {
                        iterator.remove()
                        cached.archive.close()
                    }
                }
                archiveCache[key]?.let { cached ->
                    if (!cached.archive.hasChangedSize()) {
                        cached.refs++
                        cached.lastUsedMs = now
                        return cached
                    }
                    archiveCache.remove(key)
                    cached.retired = true
                    if (cached.refs == 0) cached.archive.close()
                }
            }
            val archive = open(resolver, underlyingUri) ?: return null
            try {
                // Parse the central directory now: a corrupt archive fails here,
                // exactly as when openEntry first touched fileSystem, and is
                // never cached.
                archive.fileSystem
            } catch (e: Throwable) {
                archive.close()
                throw e
            }
            val fresh = CachedArchive(archive)
            synchronized(cacheLock) {
                archiveCache[key]?.let { existing ->
                    if (!existing.archive.hasChangedSize()) {
                        existing.refs++
                        existing.lastUsedMs = SystemClock.elapsedRealtime()
                        archive.close()
                        return existing
                    }
                }
                fresh.refs = 1
                archiveCache[key] = fresh
                while (archiveCache.size > MAX_CACHED_ARCHIVES) {
                    val eldest = archiveCache.entries.firstOrNull { it.value.refs == 0 } ?: break
                    archiveCache.remove(eldest.key)
                    eldest.value.archive.close()
                }
                return fresh
            }
        }

        private fun releaseCached(cached: CachedArchive) {
            synchronized(cacheLock) {
                cached.refs--
                cached.lastUsedMs = SystemClock.elapsedRealtime()
                if (cached.refs == 0 && cached.retired) {
                    cached.archive.close()
                }
            }
        }''')

rep(ZIP, '''            val entryName = uri.fragment ?: throw IOException("ZIP URI has no entry name: $uri")
            open(resolver, uri.toUnderlyingZipUri())?.let { archive ->
                val stream = try {
                    archive.fileSystem.source(entryName.toZipEntryPath()).buffer().inputStream()
                } catch (e: Throwable) {
                    archive.close()
                    throw e
                }
                return object : FilterInputStream(stream) {
                    override fun close() {
                        try {
                            super.close()
                        } finally {
                            archive.close()
                        }
                    }
                }
            }''',
    '''            val entryName = uri.fragment ?: throw IOException("ZIP URI has no entry name: $uri")
            acquireCached(resolver, uri.toUnderlyingZipUri())?.let { cached ->
                val stream = try {
                    synchronized(cached.archive) {
                        cached.archive.fileSystem.source(entryName.toZipEntryPath()).buffer().inputStream()
                    }
                } catch (e: Throwable) {
                    releaseCached(cached)
                    throw e
                }
                return object : FilterInputStream(stream) {
                    private val released = AtomicBoolean(false)

                    override fun close() {
                        try {
                            super.close()
                        } finally {
                            if (released.compareAndSet(false, true)) {
                                releaseCached(cached)
                            }
                        }
                    }
                }
            }''')

rep(ZIP, '''            val entryName = uri.fragment ?: return null
            open(resolver, uri.toUnderlyingZipUri())?.use { archive ->
                return archive.fileSystem.metadataOrNull(entryName.toZipEntryPath())?.size
            }''',
    '''            val entryName = uri.fragment ?: return null
            acquireCached(resolver, uri.toUnderlyingZipUri())?.let { cached ->
                try {
                    return cached.archive.fileSystem.metadataOrNull(entryName.toZipEntryPath())?.size
                } finally {
                    releaseCached(cached)
                }
            }''')

# ------------------------------------------------------------------- version
rep(GRADLE, '\t\tversionCode = 1331', '\t\tversionCode = 1332')

# ---------------------------------------------------------------- assertions
need(AI, 'responseJsonSchema')
need(AI, 'Previous page (context only')
need(AI, 'NUMBERED_LINE')
absent(AI, 'substringAfter(". "')
absent(AI, 'Thread.sleep')
need(ENGINE, 'return kept.sortedWith(compareBy({ it.top }, { it.left }))')
need(ENGINE, 'Bitmap.createScaledBitmap')
need(GOOGLE, 'size > 3')
need(RENDERER, 'binary search over them')
absent(RENDERER, 'longestWordWidth')
need(CACHE, 'fun hasCurrentPage')
need(CACHE, 'RENDER_VERSION = 7')
need(RUNNER, '"ai2:')
need(RUNNER, 'previousContext(context, page, config, overlay)')
need(RUNNER, 'MIN_OCR_LETTERS = 2')
need(MLKIT, 'Never keep it')
absent(BASE_APP, 'aniyomiExtensionManager().initialize()')
need(BASE_APP, 'mihonExtensionManager().initialize()')
need(ZIP, 'acquireCached')
need(GRADLE, 'versionCode = 1332')

print('r46: translation quality + pipeline/app speed, versionCode 1332')
