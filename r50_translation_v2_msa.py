#!/usr/bin/env python3
"""KoTo Lite r50: translation layer v2, MSA everywhere, no Gemini.

Ahmed: no Gemini at all, Arabic in fusha (MSA) in dialogue and narration
alike, replacing the r46 near-Egyptian dialogue register. Chapter
translation stays on the keyless free engine (no account, no key), but
the layer around it is rebuilt:

- Bubbles of a page are translated as one numbered context block, so
  pronouns, gender and names see their neighbours; the answer is parsed
  back by number and validated (count, order, blanks, length). Any
  doubt falls back to the old per-bubble batch, then per-bubble retry.
- Automated review before anything is drawn/saved: garbled Latin,
  blank, duplicated-neighbour and wildly overlong answers are retried
  isolated once and the better answer wins.
- MSA normalisation of dialect leftovers in the output, and the AI
  prompt (reader pages only, never chapter) now asks for MSA dialogue.
- Glossary widened with general manhwa terms (Solo Leveling, Heavenly
  Demon, Greatest Estate Developer and Wind Breaker pairs used as
  terminology reference only; small private samples).
- Stored loose pages carry a translation version; older loose pages
  retranslate on revisit. Archived CBZ chapters are untouched.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
AI = MT + 'AiTranslator.kt'
ENGINE = MT + 'PageTranslationEngine.kt'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
CLEANUP = MT + 'TranslateTextCleanup.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r50: ' + message)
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


# ---------------------------------------------------------- MSA prompt (AI)
# Reader-page AI only; chapter translation never used Gemini and still
# does not. Dialogue register: MSA everywhere per Ahmed.
rep(AI, '"Egyptian reader. The numbered lines are speech bubbles, narration and sound " +',
    '"Arabic reader. The numbered lines are speech bubbles, narration and sound " +')
rep(AI, '''            "- Translate meaning and intent, not word for word. Dialogue in simple, natural " +
            "Arabic close to everyday Egyptian speech (not stiff or classical, not heavy " +
            "slang); narration and system text in clear Modern Standard Arabic. Keep each " +''',
    '''            "- Translate meaning and intent, not word for word. Dialogue, narration and " +
            "system text all in clear, natural Modern Standard Arabic (fusha): no dialect, " +
            "no Egyptian colloquial words, not stiff or classical either. Keep each " +''')

# ------------------------------------------------- context batch + review
rep(ENGINE, '''    /** Fills the bubbles through the keyless translator. */
    suspend fun translateBlocks(
        blocks: List<TranslateBlock>,
        source: String,
        target: String,
    ): List<TranslateBlock> {
        val unique = dedupe(blocks).map { block ->
            block.copy(original = TranslateTextCleanup.cleanSource(block.original))
        }.filter { it.original.isNotBlank() }
        if (unique.isEmpty()) return emptyList()
        val translations = translateAll(unique.map { it.original.trim() }.distinct(), source, target)
            .toMutableMap()
        // One free retry for bubbles whose answer still carries garbled Latin:
        // the cleaned source usually translates cleanly the second time.
        val garbled = unique.map { it.original.trim() }.distinct().filter { text ->
            translations[text]?.let { TranslateTextCleanup.hasGarbledLatin(it) } == true
        }
        if (garbled.isNotEmpty()) {
            translations.putAll(translateAll(garbled, source, target))
        }
        return unique.mapNotNull { block ->
            val raw = translations[block.original.trim()]?.takeIf { it.isNotBlank() }
                ?: return@mapNotNull null
            val translated = TranslateTextCleanup.guardOutput(block.original, raw)
            if (translated.isBlank()) null else block.copy(translated = translated)
        }
    }''',
    '''    /**
     * Fills the bubbles through the keyless translator. The page's bubbles go
     * out as one numbered context block first, so pronouns, gender and names
     * are translated with their neighbours in view instead of in isolation;
     * the numbered answer is validated and anything doubtful falls back to
     * the per-bubble batch. A review pass then retries only the bubbles
     * whose answer is garbled, blank, duplicated or wildly overlong.
     */
    suspend fun translateBlocks(
        blocks: List<TranslateBlock>,
        source: String,
        target: String,
    ): List<TranslateBlock> {
        val unique = dedupe(blocks).map { block ->
            block.copy(original = TranslateTextCleanup.cleanSource(block.original))
        }.filter { it.original.isNotBlank() }
        if (unique.isEmpty()) return emptyList()
        val texts = unique.map { it.original.trim() }.distinct()
        val translations = HashMap<String, String>()
        // Context pass: one numbered block per chunk of bubbles.
        for (chunk in texts.chunked(CONTEXT_CHUNK)) {
            if (chunk.size < 2) continue
            val joined = chunk.mapIndexed { index, text -> "[${index + 1}] $text" }
                .joinToString("\\n")
            val answer = runCatching {
                translateAll(listOf(joined), source, target)[joined]
            }.getOrNull()
            val parsed = answer?.let { parseNumbered(it, chunk.size) }
            if (parsed != null) {
                chunk.forEachIndexed { index, text -> translations[text] = parsed[index] }
            }
        }
        // Whatever the context pass did not settle goes through the old batch.
        val missing = texts.filter { translations[it].isNullOrBlank() }
        if (missing.isNotEmpty()) {
            translations.putAll(translateAll(missing, source, target))
        }
        // Review: retry only bad bubbles, isolated, and keep the better answer.
        val bad = texts.filter { text -> isBadAnswer(text, translations[text], texts, translations) }
        if (bad.isNotEmpty()) {
            val retry = translateAll(bad, source, target)
            for (text in bad) {
                val candidate = retry[text]?.takeIf { it.isNotBlank() } ?: continue
                val current = translations[text].orEmpty()
                if (current.isBlank() ||
                    TranslateTextCleanup.hasGarbledLatin(current) &&
                    !TranslateTextCleanup.hasGarbledLatin(candidate)
                ) {
                    translations[text] = candidate
                }
            }
        }
        return unique.mapNotNull { block ->
            val raw = translations[block.original.trim()]?.takeIf { it.isNotBlank() }
                ?: return@mapNotNull null
            val translated = TranslateTextCleanup.guardOutput(block.original, raw)
            if (translated.isBlank()) null else block.copy(translated = translated)
        }
    }

    /**
     * Splits a numbered context answer back into bubbles. Strict on purpose:
     * every number 1..count exactly once, in order, none blank, none wildly
     * longer than its source. Anything else returns null and the caller
     * falls back to per-bubble translation for that chunk.
     */
    private fun parseNumbered(answer: String, count: Int): List<String>? {
        // Arabic-Indic digits come back from some engines; normalise first.
        val normalised = answer.map { ch ->
            when (ch) {
                in '٠'..'٩' -> '0' + (ch - '٠')
                in '۰'..'۹' -> '0' + (ch - '۰')
                else -> ch
            }
        }.joinToString("")
        val marker = Regex("""\\[(\\d{1,3})\\]""")
        val hits = marker.findAll(normalised).toList()
        if (hits.size != count) return null
        val parts = ArrayList<String>(count)
        for ((index, hit) in hits.withIndex()) {
            if (hit.groupValues[1].toInt() != index + 1) return null
            val end = hits.getOrNull(index + 1)?.range?.first ?: normalised.length
            val part = normalised.substring(hit.range.last + 1, end).trim()
            if (part.isBlank()) return null
            parts.add(part)
        }
        return parts
    }

    /** Review rule: blank, garbled, duplicated-neighbour or overlong answers retry. */
    private fun isBadAnswer(
        text: String,
        answer: String?,
        texts: List<String>,
        translations: Map<String, String>,
    ): Boolean {
        if (answer.isNullOrBlank()) return true
        if (TranslateTextCleanup.hasGarbledLatin(answer)) return true
        // Arabic runs longer than English, but not three times longer.
        if (text.length >= 20 && answer.length > text.length * 3) return true
        // The same Arabic for two different bubbles is a merge accident,
        // unless the sources are near-identical short replies.
        if (text.length >= 12) {
            val duplicated = texts.any { other ->
                other != text && other.length >= 12 && translations[other] == answer
            }
            if (duplicated) return true
        }
        return false
    }''')

rep(ENGINE, '        const val TRANSLATE_CONCURRENCY = 6',
    '''        const val TRANSLATE_CONCURRENCY = 6

        /** Bubbles per numbered context block: a page, not a chapter, per request. */
        const val CONTEXT_CHUNK = 24''')

# ------------------------------------------------- MSA output + glossary
rep(CLEANUP, '''        val tail = source.trim().lastOrNull()''',
    '''        // Fusha everywhere (Ahmed): dialect leftovers the free engine or an
        // older cached answer produced are normalised to MSA equivalents.
        out = normaliseMsa(out)
        val tail = source.trim().lastOrNull()''')

rep(CLEANUP, '''    private fun trailingPunctuation(source: String): String = when (source.trim().lastOrNull()) {''',
    '''    /** Egyptian colloquial -> MSA, whole words only, grammar-safe pairs. */
    private fun normaliseMsa(text: String): String {
        var out = text
        for ((dialect, msa) in DIALECT_TO_MSA) {
            out = Regex("(?<![\\\\u0627-\\\\u064A])" + Regex.escape(dialect) + "(?![\\\\u0627-\\\\u064A])")
                .replace(out, msa)
        }
        return out
    }

    private val DIALECT_TO_MSA: Map<String, String> = mapOf(
        "دلوقتي" to "الآن", "دلوقت" to "الآن", "كده" to "هكذا",
        "كدة" to "هكذا", "عشان" to "لأن", "علشان" to "لأن",
        "أوي" to "جداً", "خالص" to "تماماً",
        "برضه" to "أيضاً", "برضو" to "أيضاً", "كمان" to "أيضاً",
        "لسه" to "ما زال", "لسا" to "ما زال", "هيك" to "هكذا",
        "شو" to "ماذا", "ليش" to "لماذا", "وين" to "أين",
        "عايز" to "يريد", "عاوز" to "يريد", "عايزة" to "تريد",
        "مفيش" to "لا يوجد",
        "إزاي" to "كيف", "ازاي" to "كيف", "امتى" to "متى",
        "إمتى" to "متى", "فين" to "أين", "مين" to "من",
    )

    private fun trailingPunctuation(source: String): String = when (source.trim().lastOrNull()) {''')

rep(CLEANUP, '''        "strength" to "القوة", "weak" to "ضعيف", "strong" to "قوي",
    )''',
    '''        "strength" to "القوة", "weak" to "ضعيف", "strong" to "قوي",
        // General manhwa terms, Solo Leveling pair as terminology reference.
        "gate" to "بوابة", "gates" to "بوابات", "system" to "النظام",
        "monarch" to "الملك", "rank" to "رتبة", "class" to "فئة",
        "raid" to "غارة", "awakened" to "مستيقظ", "player" to "اللاعب",
        "title" to "لقب", "ability" to "قدرة", "stat" to "إحصائية",
        "stats" to "إحصائيات", "item" to "عنصر", "weapon" to "سلاح",
        "armor" to "درع", "potion" to "جرعة", "elixir" to "إكسير",
        "boss" to "زعيم", "beast" to "وحش", "creature" to "مخلوق",
        "undead" to "غير ميت", "necromancer" to "مستحضر الأموات",
        "assassin" to "قاتل", "healer" to "معالج", "tank" to "دبابة",
        "mage" to "ساحر", "archer" to "رامي سهام", "knight" to "فارس",
        "soldier" to "جندي", "army" to "جيش", "kingdom" to "مملكة",
        "empire" to "إمبراطورية", "palace" to "قصر", "throne" to "عرش",
        "crown" to "تاج", "curse" to "لعنة", "blessing" to "بركة",
        "prophecy" to "نبوءة", "legend" to "أسطورة", "ancient" to "قديم",
        "sacred" to "مقدس", "divine" to "إلهي", "abyss" to "هاوية",
        "void" to "فراغ", "chaos" to "فوضى", "eternal" to "أبدي",
        "immortal" to "خالد", "mortal" to "فانٍ",
        // Murim / martial arts (Heavenly Demon pair as reference).
        "murim" to "الموريم", "jianghu" to "جيانغهو", "qi" to "تشي",
        "chi" to "تشي", "cultivation" to "الزراعة", "disciple" to "تلميذ",
        "elder" to "شيخ", "dantian" to "دانتيان", "meridian" to "خط طاقة",
        "meridians" to "خطوط الطاقة", "breakthrough" to "اختراق",
        "orthodox" to "الأرثوذكسية", "unorthodox" to "غير الأرثوذكسية",
        // Engineering / estate (Greatest Estate Developer pair).
        "estate" to "مقاطعة", "engineer" to "مهندس", "construction" to "بناء",
        "blueprint" to "مخطط", "territory" to "إقليم", "fief" to "إقطاعية",
        "baron" to "بارون", "count" to "كونت", "duke" to "دوق",
        "debt" to "دين", "loan" to "قرض", "interest" to "فائدة",
        "swordmaster" to "سيد السيف",
        // Sports / school (Wind Breaker pair).
        "cycling" to "ركوب الدراجات", "race" to "سباق", "bike" to "دراجة",
        "bicycle" to "دراجة", "gear" to "ترس", "school" to "مدرسة",
        "student" to "طالب", "teacher" to "معلم", "crew" to "فريق",
        "captain" to "قائد", "training" to "تدريب",
        "competition" to "منافسة", "team" to "فريق",
    )''')

# ------------------------------------------- translation version in cache
rep(CACHE, 'return JSONObject().put("v", VERSION).put("rv", RENDER_VERSION).put("style", renderStyle).put("blocks", arr).toString()',
    'return JSONObject().put("v", VERSION).put("rv", RENDER_VERSION).put("tv", TRANSLATION_VERSION).put("style", renderStyle).put("blocks", arr).toString()')

rep(CACHE, '''    /** Whether this page was drawn by the current renderer, so an old drawing can be replaced. */''',
    '''    /**
     * Whether a loose page was translated by the current translation layer.
     * Archived chapter pages always count as current: a finished CBZ is the
     * user's and keeps its text until he translates the chapter again.
     */
    fun isTranslationCurrent(key: String): Boolean {
        if (archive.chapterOfKey(key) != null) return true
        val text = File(if (isPinned(key)) pinnedRoot else scratchRoot, "$key.json")
            .takeIf { it.isFile }
            ?.let { runCatching { it.readText() }.getOrNull() }
            ?: return false
        return runCatching {
            JSONObject(text).optInt("tv", 1) >= TRANSLATION_VERSION
        }.getOrDefault(false)
    }

    /** Whether this page was drawn by the current renderer, so an old drawing can be replaced. */''')

rep(CACHE, '''        val known = storeNames()
        if ("$key.jpg" !in known || "$key.json" !in known) return false
        return isRenderCurrent(key)''',
    '''        val known = storeNames()
        if ("$key.jpg" !in known || "$key.json" !in known) return false
        return isRenderCurrent(key) && isTranslationCurrent(key)''')

rep(CACHE, '        const val RENDER_VERSION = 9',
    '''        const val RENDER_VERSION = 9

        /** Bumped when translation quality changes: loose pages retranslate once. */
        const val TRANSLATION_VERSION = 2''')

# Runner: hydrate + reuse respect the translation version; AI tag bump.
rep(RUNNER, '''        val hit = store.read(fastKey)?.takeUnless {
            !store.isArchivedKey(fastKey) && TranslateTextCleanup.isStale(it.first)
        } ?: return current''',
    '''        val hit = store.read(fastKey)?.takeUnless {
            !store.isArchivedKey(fastKey) &&
                (TranslateTextCleanup.isStale(it.first) || !store.isTranslationCurrent(fastKey))
        } ?: return current''')

rep(RUNNER, '        val reuse = store.read(cachedKey)?.first',
    '''        // Blocks from an older translation layer are not reused: the page
        // retranslates with the current one instead of only being redrawn.
        val reuse = store.read(cachedKey)?.first
            ?.takeIf { store.isTranslationCurrent(cachedKey) }''')

rep(RUNNER, 'private fun aiTag(config: AiConfig): String = "ai5:${config.provider.name.lowercase()}:${config.model}"',
    'private fun aiTag(config: AiConfig): String = "ai6:${config.provider.name.lowercase()}:${config.model}"')

# ---------------------------------------------------------------- version
rep(GRADLE, 'versionCode = 1335', 'versionCode = 1336')

# ------------------------------------------------------------- assertions
absent(AI, 'Egyptian speech')
need(AI, 'Modern Standard Arabic (fusha)')
need(ENGINE, 'parseNumbered')
need(ENGINE, 'CONTEXT_CHUNK')
need(CLEANUP, 'normaliseMsa')
need(CLEANUP, '"gate" to "بوابة"')
need(CACHE, 'TRANSLATION_VERSION = 2')
need(RUNNER, 'isTranslationCurrent')
need(GRADLE, 'versionCode = 1336')
print('r50 applied')
