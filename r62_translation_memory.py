#!/usr/bin/env python3
"""KoTo Lite r62 (translation part only): per-title name memory, scene
context across the page boundary, and suspicious-only review.

What already existed (kept, not duplicated):
- A page's bubbles already go to the keyless engine as one numbered
  context block (chunks of 24), strictly parsed, with a per-bubble
  fallback (r50).
- Strong-signal name protection with a ~10,000-word common-English list
  (r52), a static manhwa glossary, semantic-error and sounded-out-word
  checks, and a review pass that retries blank/garbled/duplicated/
  overlong bubbles once, isolated, keeping the better answer.
- The reader AI call already gets the previous page from the disk cache
  and the series title (AiTranslator), reader pages only.

What r62 adds:
- Per-title name memory: names the r52 strong signals protected are
  remembered per mangaId + source language in one small JSON file in
  the app's own folder (max 300 entries). A name only becomes active
  after it was protected on two distinct pages, and even an active
  name must still pass isNameCandidate, so ordinary English can never
  be learned or re-activated (the r51/r52 lesson: won't/going must
  never become وونت/جوينج). Active names are protected without needing
  a fresh capital/vocative signal, keep the first Arabic spelling ever
  used for them, and are handed to the AI prompt as a glossary. Latin
  script only: Korean has no common-word list here, so auto-learning
  Hangul "names" would repeat r51; Korean still gets context + review.
- Scene context: the first numbered chunk of a page is prefixed with
  the last bubbles of the previous page (source text only, answers
  discarded), and later chunks with the tail of the chunk before, so
  pronouns and speakers survive page and chunk boundaries. If the
  prefixed answer does not parse strictly, the chunk is retried
  exactly as before r62, then per bubble: context can never cost a
  page its old translation. Chapter pages still run three at a time,
  so a previous page that has not been read yet simply contributes
  nothing (best effort, no serialising, no speed regression).
- Suspicious-only review: after the existing retry, bubbles still
  scoring badly (blank, placeholder/Hangul/Latin leftovers, garble,
  semantic error, dropped name or numbers, severe truncation,
  duplicate neighbour) are collected. A chapter run reviews them
  once, after the last page and before packing: ONE call to the
  configured AI (only when a key is configured and the engine is not
  FAST, max 40 bubbles, worst first, neighbours + glossary in the
  prompt), never whole-chapter AI. Without a key, or for what the AI
  did not fix, a Google retry (sentence by sentence, or with its
  previous bubble) is accepted only when it scores better AND its
  back-translation matches the source at least about as well. Every
  review error, timeout or missing bitmap keeps the Google page:
  review can never fail or block a chapter. Reader pages with no AI
  page coming get the Google check only, capped and time-boxed.

Deliberately not done:
- No rules-JSON layer. There is no update channel or editor UI, so a
  JSON glossary would ship and rebuild exactly like the compiled one,
  while adding a parse-failure mode on the translation path. The one
  data file that earns its keep is the per-title memory itself.
- No translation-version bump: cached loose pages and archived CBZ
  chapters keep their text; only new translations use r62.
- No model, no new dependency, OCR untouched, فصحى unchanged,
  English/Korean source unchanged, Gemini kept for reader pages,
  whole chapters stay on the free keyless engine.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
ENGINE = MT + 'PageTranslationEngine.kt'
RUNNER = MT + 'TranslateRunner.kt'
CLEANUP = MT + 'TranslateTextCleanup.kt'
AI = MT + 'AiTranslator.kt'
MEMORY = MT + 'TranslateMemory.kt'


def die(message):
    print('r62: ' + message)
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
        die(f'{path}: anchor found {found} times, expected {count}: {old[:110]!r}')
    write(path, text.replace(old, new))


MEMORY_KT = r'''package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.OkHttpClient
import org.json.JSONObject
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit

/** One bubble the free engine left doubtful, with the scene around it. */
data class SuspiciousBubble(
    val pageId: Long,
    val source: String,
    val current: String,
    /** Effective badness: the quality score, raised for duplicate/blank answers. */
    val score: Int,
    val protectedArabic: List<String>,
    val previous: String?,
    val neighbours: List<String>,
    /** Kept so a bubble the free engine left blank can be drawn after review. */
    val block: TranslateBlock? = null,
)

/**
 * How doubtful one Arabic answer is. Pure text checks only, no network: this
 * decides what is worth a second look, and whether a second look actually
 * came back better. Weak signals (a lost negation, a lost question mark)
 * never reach the threshold alone, because "not bad" correctly becomes جيد;
 * blank, garbled, untranslated or name-dropping answers always do.
 */
object TranslateQuality {

    const val THRESHOLD = 4

    private val LATIN_WORD = Regex("[A-Za-z][A-Za-z']*")
    private val PLACEHOLDER = Regex("""\{\d+\}|\[\d+\]""")
    private val FOREIGN_SCRIPT = Regex("[\\u3040-\\u30FF\\u4E00-\\u9FFF\\uAC00-\\uD7AF]")
    private val NUMBER = Regex("""\d{2,}""")
    private val LONE_LETTER = Regex("""(^|\s)[\u0627-\u064A](?=\s|[.،؟!]|$)""")
    private val TOKEN = Regex("[\\p{L}\\p{N}']+")

    /** Acronyms and stats that belong in Latin inside an Arabic bubble. */
    private val KEEP_LATIN = setOf("ok", "hp", "mp", "xp", "lv", "id", "vs", "tv", "pc", "ai", "ex", "ss")

    private val NEGATION_EN = setOf(
        "not", "never", "no", "none", "nothing", "nobody", "nowhere", "cannot",
        "don't", "doesn't", "didn't", "won't", "wouldn't", "can't", "couldn't",
        "isn't", "aren't", "wasn't", "weren't", "haven't", "hasn't", "shouldn't",
    )
    private val NEGATION_AR = listOf(
        "لا ", "لم ", "لن ", "ليس", "ليست", "ما ", "غير", "أبدا", "أبدًا",
        "دون", "مستحيل", "كلا", "ولا", "فلا",
    )
    private val STOPWORDS = setOf(
        "the", "and", "for", "with", "that", "this", "you", "your", "are", "was",
        "were", "have", "has", "had", "will", "would", "can", "could", "but",
        "from", "they", "them", "then", "than", "what", "when", "where", "who",
        "all", "any", "into", "out", "just", "like", "get", "got", "she", "her",
        "his", "him", "its", "our", "their", "there", "here", "been", "being",
    )

    fun score(source: String, answer: String, protectedArabic: List<String> = emptyList()): Int {
        val src = source.trim()
        val out = answer.trim()
        if (src.none { it.isLetter() }) return 0
        if (out.isBlank()) return 10
        // A stat line handed back unchanged (HP: 500 / 500) is the translation.
        if (out == src && src.count { it.isLetter() } <= 6) return 0
        // A lone word handed back unchanged is a sound effect, a stat or a
        // name the output guard already knows how to draw, not a failure.
        if (src.split(Regex("\\s+")).size == 1 &&
            out.trim('.', '!', '?', '…') == src.trim('.', '!', '?', '…')
        ) {
            return 0
        }
        var points = 0
        if (PLACEHOLDER.containsMatchIn(out)) points += 6
        if (FOREIGN_SCRIPT.containsMatchIn(out)) points += 5
        if (out.none { it in '؀'..'ۿ' }) points += 6
        if (TranslateTextCleanup.hasGarbledLatin(out)) points += 5
        // Sounded-out common words (وونت/جوينج) and the known inversions.
        if (TranslateTextCleanup.hasSemanticError(src, out)) points += 5
        val latin = LATIN_WORD.findAll(out).map { it.value }.filter { token ->
            token.length > 1 && token.lowercase() !in KEEP_LATIN &&
                !(token.length <= 3 && token.all { it.isUpperCase() })
        }.toList()
        points += when {
            latin.size >= 3 -> 5
            latin.size == 2 -> 4
            latin.size == 1 && latin[0].length >= 5 -> 2
            else -> 0
        }
        if (protectedArabic.any { it.isNotBlank() && it !in out }) points += 4
        // Arabic is terser than English, but a long bubble coming back at a
        // third of its length has lost a clause, not found a shorter phrasing.
        if (src.length >= 50 && out.length * 100 < src.length * 30) {
            points += 4
        } else if (src.length >= 40 && out.length * 100 < src.length * 38) {
            points += 2
        }
        if ((src.length >= 20 && out.length > src.length * 3) ||
            (out.length >= 30 && out.length > src.length * 6)
        ) {
            points += 4
        }
        val digits = out.map { ch ->
            when (ch) {
                in '٠'..'٩' -> '0' + (ch - '٠')
                in '۰'..'۹' -> '0' + (ch - '۰')
                else -> ch
            }
        }.joinToString("").replace(",", "")
        if (NUMBER.findAll(src.replace(",", "")).any { it.value !in digits }) points += 3
        val words = out.split(Regex("\\s+"))
        if (words.size >= 3 && (2 until words.size).any {
                words[it].length > 1 && words[it] == words[it - 1] && words[it] == words[it - 2]
            }
        ) {
            points += 3
        }
        val sourceWords = TOKEN.findAll(src.lowercase()).map { it.value }.toSet()
        val negated = sourceWords.any { it in NEGATION_EN } ||
            listOf("않", "못하", "없", "안 ").any { it in src }
        if (negated && NEGATION_AR.none { it in out }) points += 2
        if (LONE_LETTER.containsMatchIn(out)) points += 2
        if (src.endsWith("?") && !out.endsWith("؟") && !out.endsWith("?")) points += 1
        return points
    }

    /** A reviewed answer is taken only when it is plainly better than what it replaces. */
    fun acceptable(
        source: String,
        candidate: String,
        protectedArabic: List<String>,
        effectiveScore: Int,
    ): Boolean {
        val out = candidate.trim()
        if (out.isBlank()) return false
        if (source.count { it.isLetter() } >= 3 && out.none { it in '؀'..'ۿ' }) return false
        if (source.length >= 20 && out.length > source.length * 7 / 2) return false
        return score(source, out, protectedArabic) < effectiveScore
    }

    /** Share of the source's content words a back-translation still carries. */
    fun overlap(source: String, backTranslation: String): Double {
        fun content(text: String): Set<String> = TOKEN.findAll(text.lowercase())
            .map { it.value.trim('\'') }
            .filter { it.length >= 3 && it !in STOPWORDS }
            .toSet()
        val wanted = content(source)
        if (wanted.isEmpty()) return 0.0
        val carried = content(backTranslation)
        return wanted.count { it in carried }.toDouble() / wanted.size
    }
}
'''

MEMORY_KT += r'''
/**
 * One translation run's memory: the title's learned names, the bubbles of
 * the pages read so far (for scene context), and the doubtful bubbles a
 * chapter collects for its single review at the end.
 *
 * The title is the mangaId the caller already had: explicit in a chapter
 * queue, the reader's current title on a reader page. Zero means unknown,
 * and unknown titles learn and reuse nothing, so one series can never
 * poison another. Names live in one small JSON file per title and source
 * language in the app's own folder, never in the folder he picked.
 */
class TranslateSession(
    context: Context,
    private val mangaId: Long,
    private val sourceLanguage: String,
    private val title: String? = null,
    private val chapterId: Long = 0L,
    private val pageOrder: List<Long> = emptyList(),
    private val fixedPrevious: List<String> = emptyList(),
    /** Chapter run: collect doubtful bubbles and review them once at the end. */
    val deferReview: Boolean = false,
    /** The configured AI may do that one chapter review. Never a whole chapter. */
    private val allowAiReview: Boolean = false,
    /** Reader page with no AI page coming: the free check may run in place. */
    val immediateReview: Boolean = false,
) {

    private val appContext = context.applicationContext
    private val pagesRead = ConcurrentHashMap<Long, List<String>>()
    private val collected = ConcurrentHashMap<Long, List<SuspiciousBubble>>()

    private class Entry(
        var arabic: String,
        var seen: Int,
        var updated: Long,
        var lastPage: Long,
    )

    // ---- per-title name memory -------------------------------------------

    private fun memoryKey(): String? =
        if (mangaId == 0L || sourceLanguage != "en") null else "$mangaId|$sourceLanguage"

    private fun entries(): MutableMap<String, Entry>? {
        val key = memoryKey() ?: return null
        synchronized(MEMORY_LOCK) {
            return MEMORY_CACHE.getOrPut(key) { loadEntries() }
        }
    }

    private fun memoryFile(): File =
        File(File(appContext.filesDir, "translate_memory"), "${mangaId}_$sourceLanguage.json")

    private fun loadEntries(): MutableMap<String, Entry> {
        val out = LinkedHashMap<String, Entry>()
        val text = runCatching { memoryFile().readText() }.getOrNull() ?: return out
        val names = runCatching { JSONObject(text).optJSONObject("names") }.getOrNull() ?: return out
        for (name in names.keys()) {
            val item = names.optJSONObject(name) ?: continue
            val arabic = item.optString("ar").trim()
            // A hand-edited or torn file must not teach the app anything odd.
            if (!NAME_SHAPE.matches(name) || arabic.length !in 2..32 ||
                arabic.none { it in '؀'..'ۿ' }
            ) {
                continue
            }
            out[name] = Entry(
                arabic,
                item.optInt("seen", 1).coerceIn(1, 999),
                item.optLong("t", 0L),
                item.optLong("p", 0L),
            )
            if (out.size >= MAX_NAMES) break
        }
        return out
    }

    private fun saveEntries(entries: Map<String, Entry>) {
        runCatching {
            val names = JSONObject()
            for ((name, entry) in entries) {
                names.put(
                    name,
                    JSONObject().put("ar", entry.arabic).put("seen", entry.seen)
                        .put("t", entry.updated).put("p", entry.lastPage),
                )
            }
            val file = memoryFile()
            file.parentFile?.mkdirs()
            val tmp = File(file.parentFile, file.name + ".tmp")
            tmp.writeText(JSONObject().put("v", 1).put("names", names).toString())
            if (!tmp.renameTo(file)) {
                file.writeText(tmp.readText())
                tmp.delete()
            }
        }
    }

    /**
     * Names protected on at least two distinct pages of this title. One
     * page is a signal, two are a character; that gap is what keeps a rare
     * ordinary word or an OCR misread from becoming a name for ever.
     */
    fun knownNames(): Map<String, String> {
        val entries = entries() ?: return emptyMap()
        synchronized(MEMORY_LOCK) {
            return entries.filterValues { it.seen >= 2 }.mapValues { it.value.arabic }
        }
    }

    /** The learned names that actually occur in [texts], for the AI prompt. */
    fun glossaryFor(texts: List<String>): Map<String, String> {
        val known = knownNames()
        if (known.isEmpty()) return emptyMap()
        val present = texts.flatMap { text ->
            Regex("[A-Za-z][A-Za-z']*").findAll(text).map { it.value.lowercase().trim('\'') }.toList()
        }.toSet()
        return known.filterKeys { it in present }
    }

    /**
     * Remembers the names the strong signals protected on one page. The
     * first Arabic spelling wins for ever: consistency is the whole point.
     */
    fun learn(pageId: Long, names: Map<String, String>) {
        if (names.isEmpty()) return
        val entries = entries() ?: return
        synchronized(MEMORY_LOCK) {
            var changed = false
            for ((name, arabic) in names) {
                if (!NAME_SHAPE.matches(name) || arabic.length !in 2..32 ||
                    arabic.none { it in '؀'..'ۿ' }
                ) {
                    continue
                }
                val entry = entries[name]
                if (entry == null) {
                    entries[name] = Entry(arabic, 1, System.currentTimeMillis(), pageId)
                    changed = true
                } else if (pageId == 0L || entry.lastPage != pageId) {
                    entry.seen = (entry.seen + 1).coerceAtMost(999)
                    entry.updated = System.currentTimeMillis()
                    entry.lastPage = pageId
                    changed = true
                }
            }
            if (!changed) return
            while (entries.size > MAX_NAMES) {
                val weakest = entries.entries
                    .sortedWith(compareBy({ it.value.seen }, { it.value.updated }))
                    .firstOrNull() ?: break
                entries.remove(weakest.key)
            }
            saveEntries(entries)
        }
    }

    // ---- scene context ----------------------------------------------------

    fun notePage(pageId: Long, texts: List<String>) {
        if (pageId != 0L && texts.isNotEmpty()) pagesRead[pageId] = texts
    }

    /**
     * The last bubbles before this page, source text only. Chapter pages
     * run three at a time, so the page before may not have been read yet;
     * then the one before it speaks, or nobody does. Nothing ever waits.
     */
    fun previousBubbles(pageId: Long): List<String> {
        val index = pageOrder.indexOf(pageId)
        if (index <= 0) return if (index < 0) fixedPrevious else emptyList()
        for (back in 1..2) {
            val earlier = pageOrder.getOrNull(index - back) ?: break
            pagesRead[earlier]?.takeIf { it.isNotEmpty() }?.let { return it.takeLast(4) }
        }
        return emptyList()
    }

    // ---- suspicious-only review ------------------------------------------

    fun collect(items: List<SuspiciousBubble>) {
        // One entry per page: a retried page replaces its own doubts.
        items.groupBy { it.pageId }.forEach { (pageId, pageItems) ->
            collected[pageId] = pageItems
        }
    }

    /**
     * The chapter's one review, after the last page and before packing.
     * Returns pageId -> (doubtful bubble, better Arabic). Every failure path
     * returns less, never throws: the Google chapter is already finished.
     */
    suspend fun reviewCollected(source: String, target: String): Map<Long, List<Pair<SuspiciousBubble, String>>> {
        val items = collected.values.flatten()
            .sortedByDescending { it.score }
            .take(MAX_REVIEW_BUBBLES)
        if (items.isEmpty()) return emptyMap()
        val fixes = LinkedHashMap<SuspiciousBubble, String>()
        var aiFixed = 0
        if (allowAiReview) {
            val reviewed = runReview { aiReview(items) }
            fixes.putAll(reviewed)
            aiFixed = reviewed.size
        }
        val left = items.filter { it !in fixes }.take(MAX_GOOGLE_BUBBLES)
        var googleFixed = 0
        if (left.isNotEmpty()) {
            val reviewed = runReview { googleReview(left, source, target) }
            fixes.putAll(reviewed)
            googleFixed = reviewed.size
        }
        TranslateStore.record(
            "r62 review chapter=$chapterId suspicious=${items.size} " +
                "ai=$aiFixed google=$googleFixed",
        )
        return fixes.entries.groupBy { it.key.pageId }
            .mapValues { (_, pageFixes) -> pageFixes.map { it.key to it.value } }
    }

    /** Reader page, free engine only, small and time-boxed. */
    suspend fun reviewNow(
        items: List<SuspiciousBubble>,
        source: String,
        target: String,
    ): Map<String, String> {
        val reviewed = runReview(IMMEDIATE_TIMEOUT_MS) {
            googleReview(items.take(MAX_IMMEDIATE_BUBBLES), source, target)
        }
        return reviewed.entries.associate { it.key.source to it.value }
    }

    private suspend fun runReview(
        timeoutMs: Long = REVIEW_TIMEOUT_MS,
        block: suspend () -> Map<SuspiciousBubble, String>,
    ): Map<SuspiciousBubble, String> = try {
        withTimeoutOrNull(timeoutMs) { block() } ?: emptyMap()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Throwable) {
        TranslateStore.record("r62 review skipped: ${e.message ?: e::class.java.simpleName}")
        emptyMap()
    }

    /**
     * ONE call to the AI the user configured, doubtful bubbles only, each
     * with its neighbours and the title's name glossary. No key, or the
     * engine set to FAST, means no call at all. This is the only AI a
     * chapter ever sees; the chapter itself stays on the free engine.
     */
    private suspend fun aiReview(items: List<SuspiciousBubble>): Map<SuspiciousBubble, String> {
        if (TranslateSettings.engine(appContext) == TranslateEngine.FAST) return emptyMap()
        val key = TranslateSettings.aiKey(appContext)
        if (key.isBlank()) return emptyMap()
        val config = AiConfig(
            provider = TranslateSettings.aiProvider(appContext),
            model = TranslateSettings.aiModel(appContext),
            endpoint = TranslateSettings.aiEndpoint(appContext),
            apiKey = key,
        )
        val answers = AI.translate(
            config,
            items.map { it.source },
            emptyList(),
            title,
            glossary = glossaryFor(items.flatMap { listOf(it.source) + it.neighbours }),
            lineContext = items.map { it.neighbours },
        )
        val out = LinkedHashMap<SuspiciousBubble, String>()
        items.forEachIndexed { index, item ->
            val candidate = answers.getOrNull(index)?.trim().orEmpty()
            if (TranslateQuality.acceptable(item.source, candidate, item.protectedArabic, item.score)) {
                out[item] = candidate
            }
        }
        return out
    }

    /**
     * The free second opinion. Asking the same engine the same question
     * returns its cached answer, so the retry is shaped differently: a
     * multi-sentence bubble sentence by sentence (dropped clauses come
     * back), a single sentence behind its previous bubble. A retry is
     * kept only when it scores better and its back-translation carries
     * the source's words at least about as well as the answer it replaces.
     */
    private suspend fun googleReview(
        items: List<SuspiciousBubble>,
        source: String,
        target: String,
    ): Map<SuspiciousBubble, String> {
        if (items.isEmpty()) return emptyMap()
        val plans = items.map { item ->
            val sentences = item.source.split(Regex("(?<=[.!?…])\\s+"))
                .map { it.trim() }.filter { it.isNotEmpty() }
            when {
                sentences.size >= 2 -> sentences to false
                !item.previous.isNullOrBlank() ->
                    listOf("[1] ${item.previous}\n[2] ${item.source}") to true
                else -> emptyList<String>() to false
            }
        }
        val wanted = plans.flatMap { it.first }.distinct()
        if (wanted.isEmpty()) return emptyMap()
        val answers = GoogleTranslateClient.translateBatch(CLIENT, wanted, source, target)
        val candidates = LinkedHashMap<SuspiciousBubble, String>()
        items.forEachIndexed { index, item ->
            val (requests, withPrevious) = plans[index]
            val candidate = if (withPrevious) {
                val answer = requests.firstOrNull()?.let { answers[it] }.orEmpty()
                Regex("""\[2\]\s*(.*)""", RegexOption.DOT_MATCHES_ALL)
                    .find(answer)?.groupValues?.get(1)?.trim().orEmpty()
            } else {
                val pieces = requests.map { answers[it].orEmpty() }
                if (pieces.any { it.isBlank() }) "" else pieces.joinToString(" ")
            }
            if (candidate.isNotBlank() && candidate != item.current &&
                TranslateQuality.acceptable(item.source, candidate, item.protectedArabic, item.score)
            ) {
                candidates[item] = candidate
            }
        }
        if (candidates.isEmpty()) return emptyMap()
        // Back-translation check, doubtful bubbles only, one batch.
        val backs = GoogleTranslateClient.translateBatch(
            CLIENT,
            (candidates.keys.map { it.current } + candidates.values)
                .filter { it.isNotBlank() }.distinct(),
            target,
            source,
        )
        return candidates.filter { (item, candidate) ->
            val candidateBack = backs[candidate]
            val currentBack = backs[item.current]
            if (candidateBack == null || currentBack == null || item.current.isBlank()) {
                true
            } else {
                TranslateQuality.overlap(item.source, candidateBack) + 0.15 >=
                    TranslateQuality.overlap(item.source, currentBack)
            }
        }
    }

    private companion object {
        const val MAX_NAMES = 300

        /** Doubtful bubbles one chapter may review, worst first. */
        const val MAX_REVIEW_BUBBLES = 40
        const val MAX_GOOGLE_BUBBLES = 24
        const val MAX_IMMEDIATE_BUBBLES = 8
        const val REVIEW_TIMEOUT_MS = 40_000L
        const val IMMEDIATE_TIMEOUT_MS = 15_000L

        val NAME_SHAPE = Regex("[a-z][a-z'-]{2,23}")
        val MEMORY_LOCK = Any()
        val MEMORY_CACHE = HashMap<String, MutableMap<String, Entry>>()
        val AI = AiTranslator()
        val CLIENT: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .callTimeout(30, TimeUnit.SECONDS)
            .build()
    }
}
'''


def patch_cleanup():
    # protectNames keeps its old shape for old callers; the detailed form
    # also says which source names were protected, and a title's learned
    # names may be protected without a fresh signal -- but only after
    # isNameCandidate, so memory can never resurrect ordinary English.
    rep(CLEANUP, r'''    fun protectNames(
        text: String,
        repeated: Set<String> = emptySet(),
    ): Pair<String, List<Pair<String, String>>> {
''', r'''    fun protectNames(
        text: String,
        repeated: Set<String> = emptySet(),
        known: Map<String, String> = emptyMap(),
    ): Pair<String, List<Pair<String, String>>> {
        val detailed = protectNamesDetailed(text, repeated, known)
        return detailed.first to detailed.second
    }

    /**
     * [protectNames], plus the (source name -> Arabic) pairs it protected,
     * which is what per-title memory learns from. [known] is that memory:
     * a name this title already established keeps its first spelling and
     * needs no fresh capital or vocative, but it must still be name-shaped
     * and not ordinary English, so a poisoned entry protects nothing.
     */
    fun protectNamesDetailed(
        text: String,
        repeated: Set<String> = emptySet(),
        known: Map<String, String> = emptyMap(),
    ): Triple<String, List<Pair<String, String>>, Map<String, String>> {
''')
    rep(CLEANUP,
        "            if (!hasNameSignal(text, match, token, lower, lowers, index, repeated)) {",
        "            if (!hasNameSignal(text, match, token, lower, lowers, index, repeated, known)) {")
    rep(CLEANUP, r'''        return protectedText to names.map { (placeholder, name) ->
            placeholder to transliterateName(name)
        }
''', r'''        val arabicByName = names.values.distinct().associateWith { name ->
            known[name]?.takeIf { it.isNotBlank() } ?: transliterateName(name)
        }
        return Triple(
            protectedText,
            names.map { (placeholder, name) -> placeholder to arabicByName.getValue(name) },
            arabicByName,
        )
''')
    rep(CLEANUP, r'''        index: Int,
        repeated: Set<String>,
    ): Boolean {
        if (lower in NAME_TRANSLIT) return true
        if (!isNameCandidate(lower)) return false
''', r'''        index: Int,
        repeated: Set<String>,
        known: Map<String, String> = emptyMap(),
    ): Boolean {
        if (lower in NAME_TRANSLIT) return true
        if (!isNameCandidate(lower)) return false
        // Established in this title on earlier pages: that is the signal.
        if (lower in known) return true
''')


def patch_ai():
    rep(AI, r'''    suspend fun translate(
        config: AiConfig,
        texts: List<String>,
        context: List<Pair<String, String>> = emptyList(),
        title: String? = null,
    ): List<String> = withContext(Dispatchers.IO) {
        if (texts.isEmpty()) return@withContext emptyList()
        if (config.apiKey.isBlank()) throw IllegalStateException("no api key")
        // The same line twice in one prompt is what makes a model echo it back: ask once, map back.
        val unique = LinkedHashSet(texts).toList()
        val prompt = buildPrompt(unique, context, title)
''', r'''    suspend fun translate(
        config: AiConfig,
        texts: List<String>,
        context: List<Pair<String, String>> = emptyList(),
        title: String? = null,
        glossary: Map<String, String> = emptyMap(),
        lineContext: List<List<String>> = emptyList(),
    ): List<String> = withContext(Dispatchers.IO) {
        if (texts.isEmpty()) return@withContext emptyList()
        if (config.apiKey.isBlank()) throw IllegalStateException("no api key")
        // The same line twice in one prompt is what makes a model echo it back: ask once, map back.
        val unique = LinkedHashSet(texts).toList()
        val contextByText = HashMap<String, List<String>>()
        texts.forEachIndexed { index, text ->
            if (text !in contextByText) {
                contextByText[text] = lineContext.getOrNull(index).orEmpty()
            }
        }
        val prompt = buildPrompt(
            unique,
            context,
            title,
            glossary,
            unique.map { contextByText[it].orEmpty() },
        )
''')
    rep(AI, r'''    private fun buildPrompt(
        texts: List<String>,
        context: List<Pair<String, String>>,
        title: String?,
    ): String {
        val body = texts.mapIndexed { index, text ->
            "${index + 1}. ${JSONObject.quote(text.trim())}"
        }.joinToString("\n")
''', r'''    private fun buildPrompt(
        texts: List<String>,
        context: List<Pair<String, String>>,
        title: String?,
        glossary: Map<String, String> = emptyMap(),
        lineContext: List<List<String>> = emptyList(),
    ): String {
        val body = texts.mapIndexed { index, text ->
            val head = "${index + 1}. ${JSONObject.quote(text.trim())}"
            // A reviewed bubble arrives without its page: its neighbours are
            // what say who is speaking and what a pronoun points at.
            val neighbours = lineContext.getOrNull(index).orEmpty()
                .filter { it.isNotBlank() }.take(2)
            if (neighbours.isEmpty()) {
                head
            } else {
                head + "\n   (neighbouring bubbles, context only, do not translate: " +
                    neighbours.joinToString(" | ") { JSONObject.quote(it.trim().take(220)) } + ")"
            }
        }.joinToString("\n")
        val glossaryBlock = if (glossary.isEmpty()) "" else buildString {
            append("\nNames already established in this series (use exactly these ")
            append("Arabic spellings):\n")
            for ((name, arabic) in glossary.entries.take(40)) {
                append("- ").append(name).append(" = ").append(arabic).append('\n')
            }
        }
''')
    rep(AI, '            titleBlock + contextBlock + "\\nLines:\\n" + body',
        '            titleBlock + glossaryBlock + contextBlock + "\\nLines:\\n" + body')


def patch_engine():
    rep(ENGINE, r'''    suspend fun translateBlocks(
        blocks: List<TranslateBlock>,
        source: String,
        target: String,
    ): List<TranslateBlock> {
''', r'''    suspend fun translateBlocks(
        blocks: List<TranslateBlock>,
        source: String,
        target: String,
        session: TranslateSession? = null,
        pageId: Long = 0L,
    ): List<TranslateBlock> {
''')
    rep(ENGINE, r'''        val texts = unique.map { it.original.trim() }.distinct()
        // Names travel as placeholders and come back as transliterations:
        // Franken must not become صريح, Immorte must not be dropped.
        val repeatedNames = TranslateTextCleanup.repeatedNameCandidates(texts)
        val protectedNames = texts.associateWith {
            TranslateTextCleanup.protectNames(it, repeatedNames)
        }
''', r'''        val texts = unique.map { it.original.trim() }.distinct()
        session?.notePage(pageId, texts)
        // Names travel as placeholders and come back as transliterations:
        // Franken must not become صريح, Immorte must not be dropped. A name
        // this title established on earlier pages needs no fresh signal.
        val knownNames = session?.knownNames().orEmpty()
        val repeatedNames = TranslateTextCleanup.repeatedNameCandidates(texts)
        val protectedNames = texts.associateWith {
            TranslateTextCleanup.protectNamesDetailed(it, repeatedNames, knownNames)
        }
''')
    # Scene context: prefix the numbered chunk with the bubbles before it,
    # discard their answers, and fall back to the pre-r62 chunk untouched
    # when the longer answer does not parse strictly.
    rep(ENGINE, r'''        val translations = HashMap<String, String>()
        // Context pass: one numbered block per chunk of bubbles.
        for (chunk in texts.chunked(CONTEXT_CHUNK)) {
            if (chunk.size < 2) continue
            val joined = chunk.mapIndexed { index, text -> "[${index + 1}] ${sendText(text)}" }
                .joinToString("\n")
            val answer = runCatching {
                translateAll(listOf(joined), source, target)[joined]
            }.getOrNull()
            val parsed = answer?.let { parseNumbered(it, chunk.size) }
            if (parsed != null) {
                chunk.forEachIndexed { index, text ->
                    translations[text] = restore(text, parsed[index])
                }
            }
        }
''', r'''        val translations = HashMap<String, String>()
        val pagePrevious = session?.previousBubbles(pageId).orEmpty()

        // The bubbles before a chunk, capped: context, not a second page.
        fun contextPrefix(earlier: List<String>): List<String> {
            var prefix = earlier.takeLast(4).map { it.trim().take(280) }
                .filter { it.isNotBlank() }
            while (prefix.size > 1 && prefix.sumOf { it.length } > 700) {
                prefix = prefix.drop(1)
            }
            return prefix
        }

        // One numbered block; prefix answers are read for pronouns, then thrown away.
        suspend fun translateChunk(chunk: List<String>, prefix: List<String>): Boolean {
            val sent = prefix.map {
                TranslateTextCleanup.protectNames(it, repeatedNames, knownNames).first
            } + chunk.map { sendText(it) }
            val joined = sent.mapIndexed { index, text -> "[${index + 1}] $text" }
                .joinToString("\n")
            val answer = runCatching {
                translateAll(listOf(joined), source, target)[joined]
            }.getOrNull()
            val parsed = answer?.let { parseNumbered(it, sent.size) } ?: return false
            chunk.forEachIndexed { index, text ->
                translations[text] = restore(text, parsed[prefix.size + index])
            }
            return true
        }

        // Context pass: one numbered block per chunk of bubbles, opened by
        // the tail of the previous page (or of the chunk before), so a
        // pronoun at the top of a page still knows who it points at. If the
        // longer answer does not parse, the chunk goes out again exactly as
        // it did before r62: context can never cost a page its translation.
        var earlier = pagePrevious
        for (chunk in texts.chunked(CONTEXT_CHUNK)) {
            val prefix = contextPrefix(earlier)
            var settled = false
            if (chunk.size + prefix.size >= 2) {
                settled = translateChunk(chunk, prefix)
            }
            if (!settled && prefix.isNotEmpty() && chunk.size >= 2) {
                translateChunk(chunk, emptyList())
            }
            earlier = chunk
        }
''')
    # After the existing bad-bubble retry: learn names, collect or review
    # what is still doubtful. Anchored on the return that follows it.
    rep(ENGINE, r'''        return unique.mapNotNull { block ->
            val raw = translations[block.original.trim()]?.takeIf { it.isNotBlank() }
''', r'''        if (session != null) {
            // Learn only names that actually reached the page in Arabic.
            val learned = LinkedHashMap<String, String>()
            for (text in texts) {
                val answer = translations[text].orEmpty()
                for ((name, arabic) in protectedNames.getValue(text).third) {
                    if (arabic in answer) learned[name] = arabic
                }
            }
            session.learn(pageId, learned)
            // What the retry above could not settle. A chapter collects
            // these for its one review at the end; a reader page with no AI
            // page coming gets the free check here. Clean bubbles, which
            // are nearly all of them, cost nothing either way.
            val doubtful = texts.mapIndexedNotNull { index, text ->
                val current = translations[text].orEmpty()
                val protectedArabic = protectedNames.getValue(text).second.map { it.second }
                var score = TranslateQuality.score(text, current, protectedArabic)
                if (isBadAnswer(text, current, texts, translations)) {
                    score = maxOf(score, 5)
                }
                if (score < TranslateQuality.THRESHOLD) {
                    null
                } else {
                    val previous = texts.getOrNull(index - 1) ?: pagePrevious.lastOrNull()
                    SuspiciousBubble(
                        pageId = pageId,
                        source = text,
                        current = current,
                        score = score,
                        protectedArabic = protectedArabic,
                        previous = previous,
                        neighbours = listOfNotNull(previous, texts.getOrNull(index + 1)),
                        block = unique.firstOrNull { it.original.trim() == text },
                    )
                }
            }.sortedByDescending { it.score }.take(MAX_DOUBTFUL_PER_PAGE)
            if (doubtful.isNotEmpty()) {
                if (session.deferReview) {
                    session.collect(doubtful)
                } else if (session.immediateReview) {
                    for ((text, candidate) in session.reviewNow(doubtful, source, target)) {
                        translations[text] = candidate
                    }
                }
            }
        }
        return unique.mapNotNull { block ->
            val raw = translations[block.original.trim()]?.takeIf { it.isNotBlank() }
''')
    rep(ENGINE, r'''        /** Bubbles per numbered context block: a page, not a chapter, per request. */
        const val CONTEXT_CHUNK = 24
''', r'''        /** Bubbles per numbered context block: a page, not a chapter, per request. */
        const val CONTEXT_CHUNK = 24

        /** Doubtful bubbles one page may hand to review, worst first. */
        const val MAX_DOUBTFUL_PER_PAGE = 12
''')


def patch_runner():
    # Previous page source bubbles for a reader page (the AI helper above
    # needs a config; the free engine only needs the English/Korean).
    rep(RUNNER, r'''    /**
     * The translated page if it is already on the disk, without any network. When the
''', r'''    /**
     * The last bubbles of the previous page of this chapter, source text
     * only, from the disk cache: scene context for the free engine, with no
     * extra request. A page that is not translated yet contributes nothing.
     */
    private fun previousFastSources(context: Context, page: ContentPage, overlay: Boolean): List<String> {
        val pages = ReaderPageListHolder.pages
        val index = pages.indexOfFirst { it.id == page.id }
        if (index <= 0) return emptyList()
        val chapterId = pages[index].chapterId
        val previous = (index - 1 downTo 0).firstOrNull {
            !pages[it].isChapterBreak && pages[it].chapterId == chapterId
        } ?: return emptyList()
        val store = cache(context)
        val previousId = pages[previous].id
        val blocks = store.read(store.key(previousId, overlay, FAST_TAG))?.first
            ?: store.read(store.key(previousId, !overlay, FAST_TAG))?.first
            ?: return emptyList()
        return blocks.sortedWith(compareBy({ it.top }, { it.left }))
            .takeLast(4)
            .map { it.original }
    }

    /**
     * The chapter's one suspicious-only review, after the last page and
     * before packing, so the CBZ carries the fixed bubbles. Only pages a
     * fix actually changed are redrawn, from their own image and stored
     * blocks; a page whose image or blocks cannot be had keeps the
     * translation it already has. Nothing here may fail the chapter.
     */
    private suspend fun applyChapterReview(
        context: Context,
        loader: PageLoader,
        pages: List<ContentPage>,
        session: TranslateSession,
        overlay: Boolean,
    ) {
        val fixes = try {
            session.reviewCollected(
                TranslateSettings.sourceLanguage(context),
                TranslateSettings.TARGET_LANGUAGE,
            )
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            TranslateStore.record("r62 review skipped: ${e.message ?: e::class.java.simpleName}")
            return
        }
        for ((pageId, pageFixes) in fixes) {
            val page = pages.firstOrNull { it.id == pageId } ?: continue
            var bitmap: Bitmap? = null
            try {
                val store = cache(context)
                val key = store.key(pageId, overlay, FAST_TAG)
                val stored = store.read(key)?.first ?: continue
                val bySource = pageFixes.associate { it.first.source to it.second }
                val updated = stored.map { block ->
                    val fix = bySource[block.original.trim()]
                    if (fix == null) {
                        block
                    } else {
                        val guarded = TranslateTextCleanup.guardOutput(block.original, fix)
                        if (guarded.isBlank()) block else block.copy(translated = guarded)
                    }
                }.toMutableList()
                // A bubble the free engine left blank was never stored.
                for ((item, fix) in pageFixes) {
                    val block = item.block ?: continue
                    if (updated.any { it.original.trim() == item.source }) continue
                    val guarded = TranslateTextCleanup.guardOutput(item.source, fix)
                    if (guarded.isNotBlank()) updated.add(block.copy(translated = guarded))
                }
                if (updated == stored) continue
                bitmap = loadBitmap(context, loader, page) ?: continue
                publish(
                    context,
                    bitmap,
                    pageId,
                    updated.sortedWith(compareBy({ it.top }, { it.left })),
                    overlay,
                    key,
                    TranslateStore.mutable(pageId),
                    "r62 review",
                    pinned = true,
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                TranslateStore.record(
                    "r62 review page=$pageId kept as it was: " +
                        (e.message ?: e::class.java.simpleName),
                )
            } finally {
                bitmap?.let { if (!it.isRecycled) it.recycle() }
            }
        }
    }

    /**
     * The translated page if it is already on the disk, without any network. When the
''')
    rep(RUNNER, r'''        preloaded: Bitmap? = null,
        queued: Boolean = false,
    ) {
        val store = cache(context)
        val overlay = TranslateSettings.isOverlayBackground(context)
        val config = if (fastOnly || reuseBlocks != null) null else aiConfig(context)
''', r'''        preloaded: Bitmap? = null,
        queued: Boolean = false,
        chapterSession: TranslateSession? = null,
    ) {
        val store = cache(context)
        val overlay = TranslateSettings.isOverlayBackground(context)
        val config = if (fastOnly || reuseBlocks != null) null else aiConfig(context)
        // A chapter run brings its own session (one memory, one review).
        // A reader page makes a small one for this title: the free check
        // runs only when no AI page is coming to replace the fast one.
        val session = chapterSession ?: TranslateSession(
            context,
            mangaId = TranslateSettings.currentMangaId(context),
            sourceLanguage = TranslateSettings.sourceLanguage(context),
            title = ReaderPageListHolder.mangaTitle,
            fixedPrevious = previousFastSources(context, page, overlay),
            immediateReview = config == null,
        )
''')
    rep(RUNNER, r'''                        val translatedBlocks = engine.translateBlocks(
                            blocks,
                            TranslateSettings.sourceLanguage(context),
                            TranslateSettings.TARGET_LANGUAGE,
                        )
''', r'''                        val translatedBlocks = engine.translateBlocks(
                            blocks,
                            TranslateSettings.sourceLanguage(context),
                            TranslateSettings.TARGET_LANGUAGE,
                            session,
                            page.id,
                        )
''')
    rep(RUNNER, r'''                        ai.translate(
                            config,
                            blocks.map { it.original },
                            previousContext(context, page, config, overlay),
                            ReaderPageListHolder.mangaTitle,
                        ).also {
''', r'''                        ai.translate(
                            config,
                            blocks.map { it.original },
                            previousContext(context, page, config, overlay),
                            ReaderPageListHolder.mangaTitle,
                            glossary = session.glossaryFor(blocks.map { it.original }),
                        ).also {
''')
    rep(RUNNER, r'''        pinned: Boolean,
        preloaded: Bitmap? = null,
    ): PageOutcome {
''', r'''        pinned: Boolean,
        preloaded: Bitmap? = null,
        chapterSession: TranslateSession? = null,
    ): PageOutcome {
''')
    rep(RUNNER, r'''                        preloaded = if (attempt == 0) preloaded else null,
                        queued = true,
                    )
''', r'''                        preloaded = if (attempt == 0) preloaded else null,
                        queued = true,
                        chapterSession = chapterSession,
                    )
''')
    # One session per chapter: explicit mangaId from the queue (the reader's
    # current title for the settings door), page order for scene context.
    rep(RUNNER, r'''        TranslateStore.record("chapter start chapter=$chapterId pages=${pages.size}")
''', r'''        TranslateStore.record("chapter start chapter=$chapterId pages=${pages.size}")
        val chapterSession = TranslateSession(
            context,
            mangaId = mangaId,
            sourceLanguage = TranslateSettings.sourceLanguage(context),
            title = mangaTitle,
            chapterId = chapterId,
            pageOrder = pages.map { it.id },
            deferReview = true,
            allowAiReview = true,
        )
''')
    rep(RUNNER, "translateOnePage(context, loader, page, pinned = true, preloaded = preloaded)",
        "translateOnePage(context, loader, page, pinned = true, preloaded = preloaded, chapterSession = chapterSession)")
    # After the workers, before the finally that packs the CBZ.
    rep(RUNNER, r'''                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            TranslateStore.record(
                "chapter error chapter=$chapterId: ${e.message ?: e::class.java.simpleName}",
            )
''', r'''                }
            }
            applyChapterReview(context, loader, pages, chapterSession, overlayFlag)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            TranslateStore.record(
                "chapter error chapter=$chapterId: ${e.message ?: e::class.java.simpleName}",
            )
''')


def main():
    import os
    if os.path.exists(MEMORY):
        die('TranslateMemory.kt already exists: r62 applied twice?')
    write(MEMORY, MEMORY_KT)
    patch_cleanup()
    patch_ai()
    patch_engine()
    patch_runner()
    print('r62: per-title name memory, scene context, suspicious-only review')


if __name__ == '__main__':
    main()
