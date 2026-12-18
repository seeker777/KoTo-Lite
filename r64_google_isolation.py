#!/usr/bin/env python3
"""KoTo Lite r64 part A (Google path only): stop bubbles leaking into each
other, and see the two errors the leak used to hide.

Diagnosis, against the r63 code. Since r50 a page's bubbles went to the
free engine as ONE numbered text (chunks of 24), and r62 opened that text
with the last four bubbles of the previous page as a context prefix.
Google's NMT does not read "[3]" as a wall: it translates a document, so
meaning crosses the markers. "DISAPPEARED?" after a death came back
"مات اختفى؟" (the dying leaked in), "emotionally drained" grew an extra
استنزفت. The context bought nothing Ahmed could see ("مفيش اي اختلاف
نهائي") and it is the leak's widest door, so both go: no prefix, no
numbered block, no bubble ever shares a `q` with another bubble.

How the bubbles travel now, at the same request count:

- GoogleTranslateClient already batched texts, it was the caller that
  handed it one joined string. A chunk of bubbles (now up to 32 texts /
  5000 chars, so a page that was one 24-bubble block is still one
  request, and a 25-32 bubble page drops from two to one) goes first to
  translate_a/t?client=gtx as a form POST with one `q` per bubble, the
  shape Chrome's own translate uses. The answer is accepted only when it
  is an array of exactly as many entries as bubbles sent, each a string
  or a [string, ...] pair; anything else is discarded whole, never
  guessed at, and that endpoint is latched off for the session so no
  later page pays for the probe again.
- If that endpoint refuses or answers another shape, the chunk goes to
  the translate_a/single endpoint the app already used, still one `q`
  per bubble. Its segments are mapped back in order -- segment originals
  are consumed bubble by bubble until they spell the bubble that was
  sent -- which also fixes the old mapping, keyed by segment text, that
  silently never matched a multi-sentence bubble. A bubble the mapping
  cannot prove is not guessed: it falls through.
- Whatever is still missing runs the ladder that was already there
  (single gtx, mobile web, MyMemory), side by side. No parse failure,
  shape change or refusal can fail a page or a chapter; the worst case
  is the old per-bubble ladder, and a 429/5xx still sets gtx aside for
  two minutes instead of being hammered.
  NOTE: the multi-q shape could not be live-tested from the build
  machine (Google answered its shared IP with 429 before any sample
  went through), which is exactly why acceptance is strict and every
  failure lands on an endpoint the app already ships.

The suspicious-only Google review had the same leak in miniature -- a
single sentence was retried as "[1] previous [2] source" -- so it now
retries the bubble alone. Previous-page bubbles are still collected and
seeded, because the configured-AI review and the reader AI page still
read them as scene context; only Google stopped seeing them. The
AI/Gemini reader path is untouched.

Retries had to change with isolation. Retrying a bad bubble used to be a
genuinely new question because the first ask was a numbered block; now
the first ask IS the isolated bubble, so an identical retry would be a
session-cache hit returning the same Arabic. translateBatch therefore
takes fresh=true (skip the cache read, do not write it either, so a
rejected retry cannot poison the cache), and an all-caps bubble is
retried in sentence case, the casing the engine was trained on. A
deterministic engine may still answer the same; then the bubble stays
doubtful and the capped review sees it, which is the honest outcome.

Two checks the old ones could not see (TranslateQuality, so the page
retry, the doubtful score and the review acceptance all share them):

- Short-bubble elongation. The old length check needed a source of 20+
  chars coming back 3x longer, so "DISAPPEARED?" -> "مات اختفى؟" scored
  nothing. Now a 1-2 content-word bubble is counted in content words on
  both sides (function words, هل/أنت/جدا/تماما and friends, excluded):
  one content word returning three, or a verb-shaped one returning two
  indefinite ones (مات اختفى, but not وجبة الإفطار, not هل أنت جاد؟,
  not انتظر قليلا), or two returning four, retries once, fresh and
  isolated, and a shorter sane answer wins. Rare by construction.
- Lost prefix negation. The old check knew not/never and nothing else,
  so "inhuman" -> "إنسان" and "invisible" -> "مرئي" were clean. Raw
  in-/un-/dis- prefixes would be worse than nothing (inside, united,
  universe, discover -> اكتشف, independent -> مستقل, inevitable ->
  حتمي), so this is a curated word list, and each word carries the
  positive Arabic lexemes that already say it (immortal -> خالد,
  unknown -> مجهول, unconscious -> فاقد للوعي, unhappy -> تعيس), so a
  correct translation without a لا in it is never flagged. A listed
  word with neither an Arabic negation nor one of its own lexemes in
  the answer is doubtful and retries.

Unchanged: whole chapters on the free keyless engine, Gemini kept for
reader pages and never a whole chapter, فصحى, English/Korean source,
name protection and memory, no new dependency. TRANSLATION_VERSION is
5 in r63 and is deliberately NOT bumped here -- the integrator bumps it
once for all of r64. TranslateTextCleanup.kt is not touched at all
(part B's file).
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
ENGINE = MT + 'PageTranslationEngine.kt'
GOOGLE = MT + 'GoogleTranslateClient.kt'
MEMORY = MT + 'TranslateMemory.kt'
CLEANUP = MT + 'TranslateTextCleanup.kt'
AI = MT + 'AiTranslator.kt'


def die(message):
    print('r64A: ' + message)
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


def cut(path, start, end, new):
    """Replace text[start:end] (end kept), both markers exactly once."""
    text = read(path)
    for marker in (start, end):
        if text.count(marker) != 1:
            die(f'{path}: marker found {text.count(marker)} times: {marker[:110]!r}')
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    write(path, head + new + end + tail)


if 'hasShortBubbleElongation' in read(MEMORY):
    print('r64A: Google isolation already applied, nothing to do')
    sys.exit(0)

# --------------------------------------------------------------- the client
# One q per bubble, strict shape checks, the shipped endpoint behind it.

rep(GOOGLE, 'import okhttp3.HttpUrl.Companion.toHttpUrl\n',
    'import okhttp3.FormBody\nimport okhttp3.HttpUrl.Companion.toHttpUrl\n')

rep(GOOGLE, ''' * A page's bubbles go out together instead of one request each: gtx takes several `q` values in a
 * single call and returns every segment with its source text, so the answers are matched back by
 * text. Only when gtx refuses does the ladder run, and then it runs for the whole page rather than
 * bubble by bubble. Answers are remembered by text across the whole queue, because the same short
 * lines come back page after page.''',
    ''' * A page's bubbles go out together instead of one request each, but never in the same text:
 * one `q` per bubble, because the engine translates a joined block as a document and meaning
 * leaks across the seams ("DISAPPEARED?" after a death came back with the dying in it). The
 * batch endpoint answers one entry per `q`; its answer is taken only when the shape is exactly
 * that, and behind it stands the single endpoint, its segments mapped back bubble by bubble.
 * Only what neither can prove runs the ladder. Answers are remembered by text across the whole
 * queue, because the same short lines come back page after page.''')

rep(GOOGLE, '''    private const val BASE = "https://translate.googleapis.com/translate_a/single"

    /** How many bubbles, and how much text, one request may carry. */
    private const val TEXTS_PER_REQUEST = 20
    private const val CHARS_PER_REQUEST = 3000''',
    '''    private const val BASE = "https://translate.googleapis.com/translate_a/single"

    /** The batch shape: one `q` per bubble in a form POST, one answer per `q`. */
    private const val BATCH_BASE = "https://translate.googleapis.com/translate_a/t"

    /**
     * How many bubbles, and how much text, one request may carry. A page
     * was one numbered block of 24 bubbles plus a context prefix, so 32 /
     * 5000 keeps a page at the same request count or fewer, with less
     * text in it. The single endpoint is a GET, so its fallback splits a
     * long chunk before the URL can grow into a refusal.
     */
    private const val TEXTS_PER_REQUEST = 32
    private const val CHARS_PER_REQUEST = 5000
    private const val CHARS_PER_GET = 3000''')

rep(GOOGLE, '''    @Volatile
    private var gtxBlockedUntil = 0L
''',
    '''    @Volatile
    private var gtxBlockedUntil = 0L

    /**
     * The batch endpoint answered another shape, or refused the shape
     * itself: latched for the session, so no later page pays for the
     * probe again and every chunk goes straight to the single endpoint.
     */
    @Volatile
    private var batchRefused = false
''')

rep(GOOGLE, '''    /** One page's bubbles, as few requests as the endpoint allows. */
    suspend fun translateBatch(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {''',
    '''    /**
     * One page's bubbles, as few requests as the endpoint allows.
     * [fresh] is a second opinion on bubbles already answered once: it
     * skips the session cache both ways, or the retry would be handed
     * the very answer it is doubting, and a rejected retry would
     * overwrite the answer that was kept.
     */
    suspend fun translateBatch(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
        fresh: Boolean = false,
    ): Map<String, String> {''')

rep(GOOGLE, '            val hit = cached(source, target, text)\n',
    '            val hit = if (fresh) null else cached(source, target, text)\n')
rep(GOOGLE, '            rememberAll(source, target, fromGtx, result)\n',
    '            rememberAll(source, target, fromGtx, result, store = !fresh)\n')
rep(GOOGLE, '            rememberAll(source, target, fallback(client, pending, source, target), result)\n',
    '            rememberAll(\n'
    '                source, target, fallback(client, pending, source, target), result,\n'
    '                store = !fresh,\n'
    '            )\n')

cut(GOOGLE, '    private fun viaGtx(\n', '    private suspend fun fallback(\n', r'''    private fun viaGtx(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {
        if (texts.size > 1 && !batchRefused) {
            val batch = viaGtxBatch(client, texts, source, target)
            if (batch.isNotEmpty()) return batch
        }
        return viaGtxSingle(client, texts, source, target)
    }

    /**
     * One `q` per bubble, one answer per `q`. Taken only when the answer
     * is an array of exactly as many entries as bubbles sent, each a
     * string or a [string, ...] pair (the pair carries the detected
     * language when the source is auto). Any other shape -- a joined
     * string, a short array, a refusal of the shape itself -- latches
     * this endpoint off for the session and the chunk goes to the single
     * endpoint instead: a shape change at Google can cost a probe, never
     * a page. Rate limiting and server errors are not a shape problem,
     * so they still throw and set gtx aside, exactly as before.
     */
    private fun viaGtxBatch(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {
        val url = BATCH_BASE.toHttpUrl().newBuilder()
            .addQueryParameter("client", "gtx")
            .addQueryParameter("sl", source.ifBlank { "auto" })
            .addQueryParameter("tl", target.ifBlank { "en" })
            .build()
        val form = FormBody.Builder()
        for (text in texts) form.add("q", text)
        val request = Request.Builder().url(url).header("User-Agent", USER_AGENT)
            .post(form.build()).build()
        val body = client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                if (response.code == 429 || response.code >= 500) {
                    throw IllegalStateException("gtx HTTP ${response.code}")
                }
                batchRefused = true
                TranslateStore.record("translate: batch endpoint HTTP ${response.code}, single only")
                return emptyMap()
            }
            text
        }
        val answers = runCatching { JSONArray(body) }.getOrNull()
        if (answers == null || answers.length() != texts.size) {
            batchRefused = true
            TranslateStore.record(
                "translate: batch endpoint answered ${answers?.length() ?: -1} " +
                    "for ${texts.size} bubbles, single only",
            )
            return emptyMap()
        }
        val out = LinkedHashMap<String, String>()
        texts.forEachIndexed { index, text ->
            val entry = answers.opt(index)
            val translated = when (entry) {
                is String -> entry
                is JSONArray -> entry.opt(0) as? String
                else -> null
            }?.trim().orEmpty()
            // A blank entry is one bubble's problem, not the shape's: it
            // falls through to the ladder and the rest of the page stands.
            if (translated.isNotEmpty()) out[text] = translated
        }
        return out
    }

    private fun viaGtxSingle(
        client: OkHttpClient,
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> {
        // A GET: a long chunk (Korean above all, nine encoded bytes a
        // syllable) is split before the URL can grow into a refusal.
        if (texts.size > 1 && texts.sumOf { it.length } > CHARS_PER_GET) {
            val middle = texts.size / 2
            return viaGtxSingle(client, texts.subList(0, middle), source, target) +
                viaGtxSingle(client, texts.subList(middle, texts.size), source, target)
        }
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
            val pieces = ArrayList<Pair<String, String>>()
            for (i in 0 until segments.length()) {
                val segment = segments.optJSONArray(i) ?: continue
                val piece = segment.opt(0) as? String ?: continue
                pieces.add(piece to (segment.opt(1) as? String).orEmpty())
            }
            if (texts.size == 1) {
                // One text comes back split into its sentences: join them in
                // order. Keying them by original text concatenated a sentence
                // that occurs twice under its first key.
                val joined = pieces.joinToString("") { it.first }.trim()
                return if (joined.isEmpty()) emptyMap() else mapOf(texts[0] to joined)
            }
            return mapSegments(texts, pieces)
        }
    }

    /**
     * Segments back to bubbles, in order and by proof: a bubble's
     * segment originals are consumed until they spell the bubble that
     * was sent (whitespace aside, the engine re-spaces its seams). The
     * old mapping was keyed by segment text, so a bubble of two
     * sentences never matched its own key and quietly fell to the
     * ladder. The first bubble the segments cannot spell stops the
     * mapping -- there is no honest way to resync -- and it and the rest
     * fall through to the ladder rather than be guessed at.
     */
    private fun mapSegments(
        texts: List<String>,
        pieces: List<Pair<String, String>>,
    ): Map<String, String> {
        fun bare(text: String): String = text.filter { !it.isWhitespace() }
        val out = LinkedHashMap<String, String>()
        var index = 0
        for (text in texts) {
            val wanted = bare(text)
            if (wanted.isEmpty()) break
            var spelled = ""
            val translated = StringBuilder()
            while (index < pieces.size && spelled.length < wanted.length) {
                spelled += bare(pieces[index].second)
                translated.append(pieces[index].first)
                index++
            }
            if (spelled != wanted) break
            val answer = translated.toString().trim()
            if (answer.isNotEmpty()) out[text] = answer
        }
        return out
    }

''')

rep(GOOGLE, '''        from: Map<String, String>,
        into: MutableMap<String, String>,
    ) {''',
    '''        from: Map<String, String>,
        into: MutableMap<String, String>,
        store: Boolean = true,
    ) {''')
rep(GOOGLE, '            if (cleaned != text) {\n',
    '            if (store && cleaned != text) {\n')

# --------------------------------------------------------------- the checks
# In TranslateQuality, so the page retry, the doubtful score and the
# review acceptance all read the same rule. Cleanup is part B's file.

rep(MEMORY, '\n    fun score(source: String, answer: String, protectedArabic: List<String> = emptyList()): Int {\n',
    r'''
    // ---- r64: the errors a joined block used to hide --------------------

    /** Words that carry grammar, not meaning, on the source side. */
    private val EN_FUNCTION = setOf(
        "the", "a", "an", "i", "you", "he", "she", "it", "we", "they", "me", "him",
        "her", "us", "them", "my", "your", "his", "its", "our", "their", "mine",
        "yours", "this", "that", "these", "those", "is", "are", "was", "were", "be",
        "been", "being", "am", "do", "does", "did", "will", "would", "can", "could",
        "shall", "should", "may", "might", "must", "to", "of", "in", "on", "at",
        "for", "with", "from", "by", "and", "or", "but", "if", "so", "as", "than",
        "then", "there", "here", "what", "when", "where", "who", "why", "how",
        "which", "not", "no", "yes", "just", "very", "really", "too", "also", "now",
        "all", "any", "some", "up", "out", "off", "over", "again", "still", "even",
        "don't", "doesn't", "didn't", "won't", "can't", "couldn't", "isn't", "aren't",
        "wasn't", "weren't", "haven't", "hasn't", "i'm", "you're", "he's", "she's",
        "it's", "we're", "they're", "i've", "let's", "have", "has", "had", "get",
        "got", "oh", "ah", "huh", "hey", "well", "please", "one", "away", "back",
    )

    /** The same on the Arabic side, adverbs the engine adds for free included. */
    private val AR_FUNCTION = setOf(
        "هل", "هذا", "هذه", "ذلك", "تلك", "أنت", "أنا", "هو", "هي", "نحن", "هم",
        "أنتم", "ما", "ماذا", "من", "أين", "متى", "كيف", "لماذا", "لا", "لم", "لن",
        "ليس", "ليست", "لست", "في", "على", "إلى", "عن", "مع", "أن", "إن", "أنه",
        "أنها", "أنك", "إنني", "إنه", "إنها", "كان", "كانت", "يكون", "تكون", "قد",
        "لقد", "سوف", "لك", "له", "لها", "لي", "لنا", "لهم", "به", "بها", "بك",
        "بي", "فيه", "فيها", "عليه", "عليها", "عليك", "إليه", "إليها", "إليك",
        "يا", "أيها", "أيتها", "كل", "أي", "هنا", "هناك", "الآن", "جدا", "كثيرا",
        "قليلا", "تماما", "حقا", "فورا", "أيضا", "أبدا", "دائما", "أخيرا", "بالفعل",
        "بشدة", "بقوة", "بسرعة", "ببطء", "جيدا", "حسنا", "نعم", "كلا", "هيا",
        "بنا", "ثم", "أو", "لكن", "بل", "إذا", "لو", "عندما", "بعد", "قبل", "حتى",
        "دون", "غير", "نفس", "ذات", "زال", "يعد", "تعد", "أصبح", "بات", "ظل",
        "و", "ف", "إذن", "لذا", "ربما", "لعل", "بينما", "أما", "كذلك",
    )

    /** Past and participle shapes a suffix cannot see. */
    private val IRREGULAR_VERBS = setOf(
        "gone", "dead", "lost", "broken", "taken", "fallen", "left", "came", "went",
        "saw", "found", "alive", "awake", "asleep", "hurt", "sick", "ready", "done",
        "over", "free", "safe", "trapped", "caught", "born", "beaten", "hidden",
        "forgotten", "chosen", "written", "spoken", "stolen", "frozen", "drunk",
    )
    private val ING_NOUNS = setOf(
        "king", "thing", "ring", "string", "morning", "evening", "nothing",
        "something", "anything", "everything", "ceiling", "feeling", "meeting",
        "wedding", "building", "spring", "during", "young",
    )

    /** Arabic that negates, as whole tokens: لا inside لازم is not a negation. */
    private val AR_NEGATION = setOf(
        "لا", "لم", "لن", "ليس", "ليست", "لست", "لسنا", "غير", "دون", "بلا", "عدم",
        "عديم", "عديمة", "منعدم", "ما", "كلا", "ولا", "فلا", "ألا", "مستحيل",
        "مستحيلة", "أبدا", "خال", "خالية", "فاقد", "فاقدة", "عاجز", "عاجزة",
    )

    /**
     * Negated by their prefix, each with the positive Arabic that already
     * says it. Curated on purpose: a raw in-/un-/dis- rule flags inside,
     * united, universe, discover (اكتشف), independent (مستقل) and
     * inevitable (حتمي), and a list without the Arabic beside it flags
     * immortal -> خالد and unknown -> مجهول, which are simply correct.
     */
    private val PREFIX_NEGATED = mapOf(
        "inhuman" to listOf("وحشي", "همجي", "قاس", "فظيع"),
        "invisible" to listOf("خفي", "مخفي", "مستتر"),
        "impossible" to listOf("محال", "متعذر"),
        "impossibly" to listOf("محال"),
        "immortal" to listOf("خالد", "أبدي", "سرمدي"),
        "invincible" to listOf("منيع", "قاهر", "حصين"),
        "invulnerable" to listOf("منيع", "حصين"),
        "incomplete" to listOf("ناقص"),
        "incorrect" to listOf("خاطئ", "خطأ", "غلط"),
        "incurable" to listOf("عضال", "ميؤوس"),
        "indestructible" to listOf("صلب", "متين"),
        "insensitive" to listOf("بليد", "جلف"),
        "insignificant" to listOf("تافه", "ضئيل", "طفيف"),
        "insincere" to listOf("منافق", "مراء"),
        "intangible" to listOf("معنوي"),
        "intolerable" to listOf("فظيع"),
        "invalid" to listOf("باطل", "لاغ"),
        "incapable" to listOf("عاجز"),
        "incomprehensible" to listOf("غامض", "مبهم"),
        "inconceivable" to listOf("محال"),
        "inconsistent" to listOf("متناقض", "متذبذب"),
        "inadequate" to listOf("ناقص", "قاصر"),
        "inappropriate" to listOf("مخز", "فاضح"),
        "inexplicable" to listOf("غامض"),
        "inaccurate" to listOf("خاطئ"),
        "unable" to listOf("عاجز"),
        "unarmed" to listOf("أعزل", "مجرد"),
        "unbearable" to listOf("فظيع"),
        "unbelievable" to listOf("مذهل", "مدهش", "عجيب"),
        "uncertain" to listOf("متردد", "شاك", "مريب"),
        "uncomfortable" to listOf("متوتر", "منزعج", "محرج"),
        "unconscious" to listOf("مغمي", "فاقد", "غائب"),
        "undefeated" to listOf("منتصر"),
        "unexpected" to listOf("مفاجئ", "مباغت"),
        "unfair" to listOf("ظالم", "جائر", "مجحف"),
        "unfinished" to listOf("ناقص"),
        "unfortunate" to listOf("مؤسف", "تعيس", "منحوس"),
        "unhappy" to listOf("تعيس", "حزين", "بائس"),
        "unharmed" to listOf("سليم", "سالم", "معافى"),
        "unimportant" to listOf("تافه", "طفيف"),
        "unknown" to listOf("مجهول", "مجهولة", "غريب"),
        "unlikely" to listOf("مستبعد", "بعيد"),
        "unlimited" to listOf("مطلق", "لانهائي", "واسع"),
        "unnecessary" to listOf("زائد", "فائض"),
        "unprepared" to listOf("غافل", "مباغت"),
        "unqualified" to listOf("قاصر"),
        "unreal" to listOf("وهمي", "خيالي", "زائف"),
        "unsafe" to listOf("خطر", "خطير"),
        "unseen" to listOf("خفي", "مخفي"),
        "unstable" to listOf("متذبذب", "مضطرب", "متقلب"),
        "unwilling" to listOf("رافض", "ممانع", "كاره"),
        "unworthy" to listOf("حقير", "وضيع"),
        "unwise" to listOf("أحمق", "غبي"),
        "ungrateful" to listOf("جاحد", "ناكر"),
        "unforgivable" to listOf("فظيع", "شنيع"),
        "unforgettable" to listOf("خالد", "راسخ"),
        "unstoppable" to listOf("كاسح", "جارف"),
        "untouchable" to listOf("منيع", "مقدس"),
        "unreachable" to listOf("بعيد", "منيع"),
        "unreasonable" to listOf("مفرط", "مبالغ"),
        "unreliable" to listOf("متذبذب"),
        "unaware" to listOf("غافل", "جاهل"),
        "uneasy" to listOf("قلق", "متوتر", "مضطرب"),
        "unfamiliar" to listOf("غريب", "مجهول"),
        "unhealthy" to listOf("مريض", "سقيم", "ضار"),
        "unlucky" to listOf("منحوس", "تعيس"),
        "unpleasant" to listOf("بغيض", "مقيت", "مزعج"),
        "unpopular" to listOf("مكروه"),
        "unusual" to listOf("غريب", "نادر", "شاذ"),
        "dishonest" to listOf("كاذب", "مخادع", "غشاش"),
        "disloyal" to listOf("خائن", "غادر"),
        "dissatisfied" to listOf("ساخط", "مستاء"),
        "disabled" to listOf("معاق", "عاجز", "معطل"),
        "disrespectful" to listOf("وقح", "فج"),
        "nonhuman" to listOf("وحش", "مخلوق"),
        "nonexistent" to listOf("معدوم", "وهمي"),
        "nonstop" to listOf("متواصل", "مستمر", "دائم"),
        "nonsense" to listOf("هراء", "عبث", "سخافة", "ترهات"),
        "helpless" to listOf("عاجز", "ضعيف"),
        "hopeless" to listOf("يائس", "ميؤوس"),
        "useless" to listOf("عديم", "تافه", "فاشل"),
        "worthless" to listOf("حقير", "تافه", "عديم"),
        "powerless" to listOf("عاجز", "ضعيف"),
        "lifeless" to listOf("ميت", "جامد", "هامد"),
        "soulless" to listOf("جامد", "بارد"),
        "heartless" to listOf("قاس", "بارد", "فظ"),
        "merciless" to listOf("قاس", "وحشي", "فظ"),
        "ruthless" to listOf("قاس", "وحشي", "شرس"),
        "fearless" to listOf("شجاع", "جسور", "باسل"),
        "endless" to listOf("أبدي", "لانهائي", "سرمدي", "دائم"),
        "nameless" to listOf("مجهول"),
        "faceless" to listOf("مجهول"),
        "careless" to listOf("مهمل", "مستهتر"),
        "restless" to listOf("قلق", "مضطرب"),
        "sleepless" to listOf("أرق", "ساهر"),
        "breathless" to listOf("لاهث", "مختنق"),
        "speechless" to listOf("صامت", "مذهول", "أخرس"),
        "meaningless" to listOf("عبث", "فارغ", "تافه"),
        "defenseless" to listOf("أعزل", "ضعيف", "مكشوف"),
    )

    /** Tokens with the vowel marks off, or مُستنزف would read as three words. */
    private fun qualityTokens(text: String): List<String> =
        TOKEN.findAll(text.filter { it !in '\u064B'..'\u0652' && it != '\u0670' })
            .map { it.value }.toList()

    private fun arabicTokens(text: String): List<String> =
        qualityTokens(text).filter { token -> token.any { it in '؀'..'ۿ' } }
            .map { token ->
                // والآن and فلا are a conjunction wearing the word.
                val bare = token.drop(1)
                if (token.length > 2 && (token[0] == 'و' || token[0] == 'ف') &&
                    (bare in AR_FUNCTION || bare in AR_NEGATION)
                ) {
                    bare
                } else {
                    token
                }
            }

    private fun isVerbShaped(word: String): Boolean =
        word in IRREGULAR_VERBS ||
            (word.length >= 5 && word.endsWith("ed")) ||
            (word.length >= 6 && word.endsWith("ing") && word !in ING_NOUNS)

    /**
     * A bubble of one or two content words coming back with meaning it
     * never carried. The old check needed 20+ source chars at 3x, so
     * "DISAPPEARED?" -> "مات اختفى؟" was clean by every rule there was.
     * Counted in content words on both sides, and narrow: one content
     * word returning three, a verb-shaped one returning two indefinite
     * ones (مات اختفى, but not وجبة الإفطار, whose ال gives the compound
     * away, and not انتظر قليلا or هل أنت جاد؟), or two returning four.
     * A sound effect that grows an adjective pays one retry and keeps
     * its text unless the retry is shorter and sane.
     */
    fun hasShortBubbleElongation(source: String, answer: String): Boolean {
        if (answer.none { it in '؀'..'ۿ' }) return false
        val words = qualityTokens(source).map { it.lowercase().trim('\'') }
            .filter { word -> word.any { it.isLetter() } && word !in EN_FUNCTION }
        if (words.size !in 1..2) return false
        val arabic = arabicTokens(answer).filter { it !in AR_FUNCTION }
        return when (words.size) {
            1 -> arabic.size >= 3 ||
                (arabic.size == 2 && isVerbShaped(words[0]) &&
                    arabic.none { it.startsWith("ال") })
            else -> arabic.size >= 4
        }
    }

    /**
     * A listed in-/un-/dis-/non-/-less word whose answer carries neither
     * an Arabic negation nor one of the positive lexemes that already
     * say it: "inhuman" -> "إنسان", "invisible" -> "مرئي". A negation
     * anywhere in the bubble settles it, related or not -- missing one
     * doubtful bubble is cheaper than doubting clean pages.
     */
    fun hasLostPrefixNegation(source: String, answer: String): Boolean {
        if (answer.none { it in '؀'..'ۿ' }) return false
        val words = qualityTokens(source).map { it.lowercase().trim('\'') }
        val listed = words.mapNotNull { word ->
            PREFIX_NEGATED.entries.firstOrNull { (key, _) ->
                word == key || (word.startsWith(key) &&
                    word.removePrefix(key) in listOf("s", "es", "ed", "ing", "ly", "ness", "er", "est"))
            }
        }
        if (listed.isEmpty()) return false
        if (arabicTokens(answer).any { it in AR_NEGATION }) return false
        return listed.any { (_, accepted) -> accepted.none { it in answer } }
    }

    /**
     * The bubble as a second opinion should hear it. Lettering is all
     * caps; the engine was trained on sentences, and a shouted bubble
     * asked again in sentence case is a different question, where the
     * same string again is the same answer. Anything with a lowercase
     * letter, or no case at all (Korean), goes back as it is.
     */
    fun retryVariant(source: String): String {
        val letters = source.filter { it.isLetter() }
        if (letters.length < 3 || letters.any { it.isLowerCase() } ||
            letters.none { it.isUpperCase() }
        ) {
            return source
        }
        val lower = source.lowercase()
        val first = lower.indexOfFirst { it.isLetter() }
        if (first < 0) return source
        return lower.replaceRange(first, first + 1, lower[first].uppercase())
            .replace(" i ", " I ").replace(" i'", " I'")
    }

    fun score(source: String, answer: String, protectedArabic: List<String> = emptyList()): Int {
''')

rep(MEMORY, '        if (negated && NEGATION_AR.none { it in out }) points += 2\n',
    '        if (negated && NEGATION_AR.none { it in out }) points += 2\n'
    '        // A short bubble that grew a verb, and a prefix negation that\n'
    '        // came back positive: fluent, wrong, and invisible before r64.\n'
    '        if (hasShortBubbleElongation(src, out)) points += 3\n'
    '        if (hasLostPrefixNegation(src, out)) points += 3\n')

# The review's own numbered pair goes too: a doubtful bubble is retried
# alone, fresh, never behind its neighbour.
rep(MEMORY, '''     * multi-sentence bubble sentence by sentence (dropped clauses come
     * back), a single sentence behind its previous bubble. A retry is''',
    '''     * multi-sentence bubble sentence by sentence (dropped clauses come
     * back), a single sentence alone and in sentence case -- never behind
     * its previous bubble, which is the leak r64 removed. A retry is''')

cut(MEMORY, '        val plans = items.map { item ->\n',
    '        if (candidates.isEmpty()) return emptyMap()\n', r'''        val plans = items.map { item ->
            val sentences = item.source.split(Regex("(?<=[.!?…])\\s+"))
                .map { it.trim() }.filter { it.isNotEmpty() }
            if (sentences.size >= 2) {
                sentences
            } else {
                listOf(TranslateQuality.retryVariant(item.source))
            }
        }
        val wanted = plans.flatten().distinct()
        if (wanted.isEmpty()) return emptyMap()
        // Fresh: these bubbles were already answered once, isolated, so
        // the session cache holds the very Arabic under doubt.
        val answers = GoogleTranslateClient.translateBatch(
            CLIENT, wanted, source, target, fresh = true,
        )
        val candidates = LinkedHashMap<SuspiciousBubble, String>()
        items.forEachIndexed { index, item ->
            val pieces = plans[index].map { answers[it].orEmpty() }
            val candidate = if (pieces.any { it.isBlank() }) "" else pieces.joinToString(" ")
            if (candidate.isNotBlank() && candidate != item.current &&
                TranslateQuality.acceptable(item.source, candidate, item.protectedArabic, item.score)
            ) {
                candidates[item] = candidate
            }
        }
''')

# --------------------------------------------------------------- the page
# No prefix, no numbered block: the bubbles themselves, one q each.

cut(ENGINE, '    /**\n     * Fills the bubbles through the keyless translator.',
    '    suspend fun translateBlocks(\n', '''    /**
     * Fills the bubbles through the keyless translator. Every bubble is
     * its own `q` in the page's one request, never a line of a joined
     * block and never behind the previous page: the engine translates a
     * block as a document, so a death in one bubble walked into the
     * "DISAPPEARED?" beside it, and the context that was supposed to pay
     * for that bought nothing Ahmed could see. A review pass then retries
     * only the bubbles whose answer is garbled, blank, duplicated,
     * overlong, grown a verb it never had, or missing its negation.
     * Scene context still exists -- the configured-AI review and the
     * reader AI page read it -- Google is simply not shown it any more.
     */
''')

cut(ENGINE, '        // The bubbles before a chunk, capped: context, not a second page.\n',
    '        // Review: retry only bad bubbles', '''        // The page in one request, one q per bubble (the client chunks
        // only a page longer than a request may carry, and a bubble no
        // endpoint can prove falls to its ladder there, not here).
        val answers = translateAll(texts.map { sendText(it) }, source, target)
        for (text in texts) {
            answers[sendText(text)]?.let { translations[text] = restore(text, it) }
        }
''')

cut(ENGINE, '        if (bad.isNotEmpty()) {\n', '        if (session != null) {\n', r'''        if (bad.isNotEmpty()) {
            // Fresh and in sentence case: the first ask was already this
            // bubble alone, so the same string again would be the session
            // cache handing back the answer under doubt. All the page's
            // bad bubbles still travel in one request, one q each.
            val variants = bad.associateWith { TranslateQuality.retryVariant(it) }
            val retry = translateAll(
                variants.values.distinct(), source, target, fresh = true,
            )
            fun badness(text: String, answer: String): Int =
                (if (answer.isBlank()) 4 else 0) +
                    (if (TranslateTextCleanup.hasGarbledLatin(answer)) 2 else 0) +
                    (if (TranslateTextCleanup.hasSemanticError(text, answer)) 2 else 0) +
                    (if (TranslateTextCleanup.hasDuplicateClause(answer)) 2 else 0) +
                    (if (TranslateQuality.hasShortBubbleElongation(text, answer)) 2 else 0) +
                    (if (TranslateQuality.hasLostPrefixNegation(text, answer)) 2 else 0) +
                    protectedNames.getValue(text).second.count { (_, arabic) ->
                        arabic !in answer
                    }
            for (text in bad) {
                val candidate = retry[variants.getValue(text)]
                    ?.takeIf { it.isNotBlank() } ?: continue
                val current = translations[text].orEmpty()
                // A short bubble that grew a verb: a shorter, sane retry
                // that kept its names wins even where the counts tie,
                // because the extra verb is the whole error.
                val shorterSane = TranslateQuality.hasShortBubbleElongation(text, current) &&
                    !TranslateQuality.hasShortBubbleElongation(text, candidate) &&
                    candidate.length < current.length &&
                    candidate.any { it in '؀'..'ۿ' } &&
                    !TranslateTextCleanup.hasGarbledLatin(candidate) &&
                    protectedNames.getValue(text).second.all { (_, arabic) ->
                        arabic in candidate
                    }
                if (shorterSane || badness(text, candidate) < badness(text, current)) {
                    translations[text] = candidate
                }
            }
        }
''')

# The numbered parser has no caller left.
cut(ENGINE, '    /**\n     * Splits a numbered context answer back into bubbles.',
    '    /** Review rule:', '')

rep(ENGINE, '        if (TranslateTextCleanup.hasDuplicateClause(answer)) return true\n',
    '        if (TranslateTextCleanup.hasDuplicateClause(answer)) return true\n'
    '        // One or two content words that came back with a verb they never\n'
    '        // carried, and an in-/un- word that came back positive. Both\n'
    '        // were fluent Arabic, so no length rule ever saw them.\n'
    '        if (TranslateQuality.hasShortBubbleElongation(text, answer)) return true\n'
    '        if (TranslateQuality.hasLostPrefixNegation(text, answer)) return true\n')

rep(ENGINE, '''    private suspend fun translateAll(
        texts: List<String>,
        source: String,
        target: String,
    ): Map<String, String> = translateSemaphore.withPermit {
        // One request for the page's bubbles, not one per bubble.
        GoogleTranslateClient.translateBatch(client, texts, source, target)
    }''',
    '''    private suspend fun translateAll(
        texts: List<String>,
        source: String,
        target: String,
        fresh: Boolean = false,
    ): Map<String, String> = translateSemaphore.withPermit {
        // One request for the page's bubbles, one q each, not one per bubble.
        GoogleTranslateClient.translateBatch(client, texts, source, target, fresh)
    }''')

rep(ENGINE, '''
        /** Bubbles per numbered context block: a page, not a chapter, per request. */
        const val CONTEXT_CHUNK = 24
''', '')

# -------------------------------------- post-conditions, both sides
engine = read(ENGINE)
for fragment in (
        # new behaviour
        'val answers = translateAll(texts.map { sendText(it) }, source, target)',
        'TranslateQuality.retryVariant(it)',
        'fresh = true',
        'hasShortBubbleElongation(text, answer)',
        'hasLostPrefixNegation(text, answer)',
        'val shorterSane =',
        # confirmed behaviour that must survive
        'fun groupBubbles(blocks: List<TranslateBlock>): List<TranslateBlock>',
        'dropDuplicateBlocks(',
        'protectNamesDetailed(it, repeatedNames, knownNames)',
        'session?.previousBubbles(pageId)',   # AI review still reads the scene
        'session?.notePage(pageId, texts)',
        'TranslateTextCleanup.guardOutput(block.original, raw)',
        'const val TRANSLATE_CONCURRENCY = 6',
        'MAX_DOUBTFUL_PER_PAGE = 12',
):
    assert fragment in engine, 'r64A engine post-condition missing: ' + fragment
for gone in ('parseNumbered', 'contextPrefix', 'translateChunk', 'CONTEXT_CHUNK',
             '"[${index + 1}] $text"'):
    assert gone not in engine, 'r64A engine still carries: ' + gone

google = read(GOOGLE)
for fragment in (
        'translate_a/t',
        'for (text in texts) form.add("q", text)',
        'answers.length() != texts.size',
        'batchRefused = true',
        'private fun mapSegments(',
        'if (spelled != wanted) break',
        'fresh: Boolean = false',
        'store = !fresh',
        'const val TEXTS_PER_REQUEST = 32',
        # the shipped ladder, untouched behind the new shape
        'translate_a/single',
        'viaMobileWeb(client, text, source, target)',
        'viaMyMemory(client, text, source, target)',
        'GTX_COOLDOWN_MS = 120_000L',
        'pieces.joinToString("") { it.first }',
):
    assert fragment in google, 'r64A google post-condition missing: ' + fragment

memory = read(MEMORY)
for fragment in (
        'fun hasShortBubbleElongation(source: String, answer: String): Boolean',
        'fun hasLostPrefixNegation(source: String, answer: String): Boolean',
        'fun retryVariant(source: String): String',
        '"inhuman" to listOf(',
        '"immortal" to listOf("خالد"',
        'fresh = true,',
        # r62/r63 behaviour that must survive
        'const val THRESHOLD = 3',
        'fun knownNames(): Map<String, String>',
        'fun previousBubbles(pageId: Long): List<String>',
        'MAX_REVIEW_BUBBLES = 40',
        'allowAiReview',
        'fun overlap(source: String, backTranslation: String): Double',
):
    assert fragment in memory, 'r64A memory post-condition missing: ' + fragment
assert '[1] ${item.previous}' not in memory, 'r64A review still numbers a pair'
for ordinary in ('"discover"', '"inside"', '"united"', '"universe"',
                 '"independent"', '"inevitable"', '"under"', '"into"'):
    assert ordinary + ' to listOf' not in memory, 'r64A curated list grew: ' + ordinary

# Part B's file and the AI reader path are not this script's to touch.
assert 'fun guardOutput(source: String, translated: String): String' in read(CLEANUP)
assert 'previous' in read(AI) or 'context' in read(AI)

print('r64A: no context prefix and no numbered block on the Google path, '
      'one q per bubble in one request (batch endpoint, strict shape, '
      'single endpoint and the old ladder behind it), fresh sentence-case '
      'retries, short-bubble elongation and curated prefix-negation checks; '
      'TRANSLATION_VERSION left at 5 for the integrator')

# --- r64 integration: bump translation cache so loose pages retranslate
# (r62 lesson: no bump = Ahmed sees nothing). Archived CBZs keep old text.
CACHE = MT + 'TranslateCache.kt'
_cache = read(CACHE)
if 'const val TRANSLATION_VERSION = 5' in _cache:
    rep(CACHE, 'const val TRANSLATION_VERSION = 5',
        'const val TRANSLATION_VERSION = 6')
assert 'const val TRANSLATION_VERSION = 6' in read(CACHE)
print('r64: TRANSLATION_VERSION 6')
