#!/usr/bin/env python3
"""KoTo Lite r48: remaining translation garble Ahmed still saw on r47.

Examples: "HERO?" came out transliterated as هيرور with the question mark
dropped; "MADNESS TAKES ROOT IN HUMAN HEARTS." came out with lowercase/digit
Latin fragments surviving inside the Arabic ("r00t", "uiiman", "ucdtc",
"Ancs") and a duplicated في.

Why r47 missed them:
- isGarbledLatin only flagged ALL-CAPS leftovers and vowelless lowercase.
  "uiiman" has vowels, "ucdtc" starts with one, "Ancs" looks like a
  capitalised name, and the token regex split "r00t" into single letters.
  So the guardrail kept them, hasGarbledLatin never triggered the free
  retry, and isStale never treated the cached page as a miss.
- guardOutput was only applied on the free-engine path; the AI merge in
  TranslateRunner drew its text unguarded.
- Sentence-casing turned lone "HERO?" into "Hero?", which reads as a name
  to the free translator, hence the transliteration.

Fixes, still no extra AI calls and chapter translation stays free:
- Garble detection is case-insensitive and digit-aware everywhere (OCR
  retry fingerprints, quality score, output guardrail, cache staleness):
  digit tokens, unknown lowercase fragments, consonant runs and impossible
  vowel doublings all count; legitimate names/acronyms are kept.
- guardOutput now also runs on the AI merge path, repairs garbled tokens
  that fuzzy-match common manhwa vocabulary (r00t -> root -> جذوراً),
  replaces leftover common English words from a small glossary, strips the
  rest, and cleans duplicated Arabic prepositions left behind.
- A lone common word (hero, king, sword...) is sent lowercase and, if the
  answer is still a transliteration, replaced from the glossary with its
  trailing punctuation preserved (HERO? -> بطل؟).
- Cache: AI tag ai3 -> ai4; loose pages cached with any-case garble or a
  transliterated common word are misses and retranslate on revisit. The
  fast tag itself is unchanged (chapter packing keys on it). Archived CBZ
  chapters keep their old text until re-translated.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
CLEANUP = MT + 'TranslateTextCleanup.kt'
RENDERER = MT + 'TranslateRenderer.kt'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r48: ' + message)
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
        die(f'{path}: anchor found {found}x, expected {count}x: {old[:90]!r}')
    write(path, text.replace(old, new))


def need(path, needle):
    if needle not in read(path):
        die(f'{path}: missing {needle[:90]!r}')


def absent(path, needle):
    if needle in read(path):
        die(f'{path}: still contains {needle[:90]!r}')


# --- token regex: digit-containing garble ("r00t") is one token, not letters ---
rep(
    CLEANUP,
    r'''    private val LATIN_TOKEN = Regex("""[A-Za-z][A-Za-z']*""")''',
    r'''    private val LATIN_TOKEN = Regex("""[A-Za-z][A-Za-z0-9']*""")''',
)

# --- cleanSource: a lone common word goes lowercase so it is not read as a name ---
rep(
    CLEANUP,
    """        text = text.replace(Regex(\"\"\"(\\w)-\\s+(\\w)\"\"\"), \"$1-$2\")
        val repaired = text.split(' ').joinToString(\" \") { repairToken(it) }
        return sentenceCase(repaired)""",
    """        text = text.replace(Regex(\"\"\"(\\w)-\\s+(\\w)\"\"\"), \"$1-$2\")
        val repaired = text.split(' ').joinToString(\" \") { repairToken(it) }
        // A lone common word ("HERO?") sentence-cased to "Hero?" reads as a
        // name and comes back transliterated; lowercase it so it translates.
        val lone = LATIN_TOKEN.findAll(repaired).map { it.value.lowercase() }.toList()
        if (lone.size == 1 && lone[0] in GLOSSARY) return repaired.lowercase()
        return sentenceCase(repaired)""",
)

# --- quality: digit tokens and unknown fragments score near zero, any case ---
rep(
    CLEANUP,
    """            score += when {
                token in WORDS -> 1.0
                token.length >= 3 && token.none { it in "aeiouy" } -> 0.0
                token.length >= 6 && splitMerged(token) != null -> 0.3
                else -> 0.5
            }""",
    """            score += when {
                token.any { it.isDigit() } -> 0.0
                token in WORDS -> 1.0
                token.length >= 3 && token.none { it in "aeiouy" } -> 0.0
                consonantRun(token) >= 3 -> 0.0
                token.length >= 6 && splitMerged(token) != null -> 0.3
                else -> 0.25
            }""",
)

# --- OCR retry fingerprints: case-insensitive, digit-aware, consonant runs ---
rep(
    CLEANUP,
    """    fun needsOcrRetry(blocks: List<TranslateBlock>): Boolean =
        blocks.any { block ->
            LATIN_TOKEN.findAll(block.original).any { match ->
                val token = match.value.lowercase().trim('\\'')
                token.length >= 3 && token !in WORDS && (
                    token.none { it in "aeiouy" } ||
                        splitMerged(token) != null ||
                        "ii" in token || "uu" in token || "aa" in token
                    )
            }
        }""",
    """    fun needsOcrRetry(blocks: List<TranslateBlock>): Boolean =
        blocks.any { block ->
            LATIN_TOKEN.findAll(block.original).any { match ->
                val token = match.value.lowercase().trim('\\'')
                token.length >= 3 && token !in WORDS && (
                    token.any { it.isDigit() } ||
                        token.none { it in "aeiouy" } ||
                        consonantRun(token) >= 3 ||
                        vowelRatio(token) < 0.34 ||
                        splitMerged(token) != null ||
                        "ii" in token || "uu" in token || "aa" in token
                    )
            }
        }

    private fun consonantRun(token: String): Int {
        var best = 0
        var run = 0
        for (ch in token) {
            if (ch.isLetter() && ch !in "aeiouy") {
                run++
                if (run > best) best = run
            } else {
                run = 0
            }
        }
        return best
    }

    private fun vowelRatio(token: String): Double {
        val letters = token.filter { it.isLetter() }
        if (letters.isEmpty()) return 0.0
        return letters.count { it in "aeiouy" }.toDouble() / letters.length
    }""",
)

# --- staleness: transliterated common words are stale too ---
rep(
    CLEANUP,
    """    fun isStale(blocks: List<TranslateBlock>): Boolean = blocks.any { block ->
        hasGarbledLatin(block.translated) ||
            (block.original.count { it.isLetter() } >= 12 && quality(block.original) < 0.35)
    }""",
    """    fun isStale(blocks: List<TranslateBlock>): Boolean = blocks.any { block ->
        hasGarbledLatin(block.translated) ||
            isTransliteratedCommonWord(block.original, block.translated) ||
            (block.original.count { it.isLetter() } >= 12 && quality(block.original) < 0.35)
    }

    /** "HERO?" stored as هيرور: a common word that was sounded out, not translated. */
    private fun isTransliteratedCommonWord(source: String, translated: String): Boolean {
        val words = LATIN_TOKEN.findAll(source).map { digitRepair(it.value.lowercase()) }.toList()
        if (words.size != 1 || words[0] !in GLOSSARY) return false
        val arabic = translated.filter { it in '؀'..'ۿ' || it == ' ' }.trim()
        return arabic.isNotEmpty() && GLOSSARY.getValue(words[0]) !in arabic
    }""",
)

# --- guardOutput + isGarbledLatin: replace both with case/digit-aware versions ---
cleanup = read(CLEANUP)
start = cleanup.index("    /**\n     * Repairs a translation:")
end = cleanup.index("    private fun repairToken")
new_guard = r'''    /**
     * Repairs a translation: a lone common word is answered from the glossary
     * (HERO? -> بطل؟, never a transliteration), known mistranslations are
     * corrected from the source, leftover/garbled Latin is replaced from the
     * glossary where it fuzzy-matches common vocabulary (r00t -> root ->
     * جذوراً) and stripped otherwise (any case, digit tokens included), the
     * duplicated prepositions stripping can leave behind are cleaned, and the
     * source's trailing punctuation is kept (a sentence continuing next page
     * ends with a comma, not a full stop). Legitimate names and acronyms stay.
     */
    fun guardOutput(source: String, translated: String): String {
        var out = translated.trim()
        if (out.isEmpty()) return out
        val sourceWords = LATIN_TOKEN.findAll(source)
            .map { digitRepair(it.value.lowercase().trim('\'')) }.toList()
        // Lone common word or known phrase: glossary answer, punctuation kept.
        val loneArabic = when {
            sourceWords.size == 1 -> GLOSSARY[sourceWords[0]]
            sourceWords == listOf("demon", "king") -> "ملك الشياطين"
            else -> null
        }
        if (loneArabic != null) return loneArabic + trailingPunctuation(source)
        val lowerSource = source.lowercase()
        if ("feast" in lowerSource) {
            out = out.replace("عيد", "وليمة").replace("مأدبة", "وليمة")
        }
        if ("demon king" in lowerSource) {
            out = Regex("""(?i)\b(the\s*)?demon\s*king\b""").replace(out, "ملك الشياطين")
            out = Regex("""(?i)\bthe\s*demon\b""").replace(out, "الشيطان")
        }
        // Arabic-shaped OCR garble of a word already translated correctly.
        if ("hearts" in sourceWords && "قلوب" in out) {
            out = out.replace("آينكس", "").replace("أينكس", "")
        }
        // Transliterations of common words become the real translation.
        for ((translit, pair) in TRANSLITERATIONS) {
            if (pair.first in sourceWords) out = out.replace(translit, pair.second)
        }
        val hasArabic = out.any { it in '؀'..'ۿ' }
        if (hasArabic) {
            out = LATIN_TOKEN.replace(out) { match ->
                val token = match.value
                val lower = digitRepair(token.lowercase().trim('\''))
                when {
                    lower in KEEP_LATIN -> token
                    lower in GLOSSARY -> GLOSSARY.getValue(lower)
                    fuzzyGlossary(lower) != null -> fuzzyGlossary(lower)!!
                    isGarbledLatin(token) -> ""
                    else -> token
                }
            }
        }
        if ("madness" in sourceWords && "root" in sourceWords) {
            out = out.replace("يأخذ جذوراً", "يتجذر").replace("يأخذ جذور", "يتجذر")
                .replace("يأخذ جذراً", "يتجذر")
        }
        out = out.replace(Regex("""\s+"""), " ")
            .replace(Regex("""(^|\s)(في|من|إلى|على|عن)\s+\2(?=\s|$)"""), "$1$2")
            .replace(Regex("""\s+([،؟.!…])"""), "$1")
            .trim()
        val tail = source.trim().lastOrNull()
        out = when (tail) {
            ',' -> out.trimEnd('.', '۔', '،') + "،"
            '?' -> if (out.endsWith('؟') || out.endsWith('?')) out else out.trimEnd('.') + "؟"
            '!' -> if (out.endsWith('!')) out else out.trimEnd('.') + "!"
            '.' -> if (out.endsWith('.')) out else out + "."
            else -> out
        }
        return out.trim()
    }

    private fun trailingPunctuation(source: String): String = when (source.trim().lastOrNull()) {
        '?' -> "؟"
        '!' -> "!"
        ',' -> "،"
        '.' -> "."
        '…' -> "…"
        else -> ""
    }

    /** "r00t" -> "root": digit-for-letter OCR slips in display lettering. */
    private fun digitRepair(token: String): String =
        token.map { ch ->
            when (ch) {
                '0' -> 'o'
                '1' -> 'l'
                '5' -> 's'
                '8' -> 'b'
                else -> ch
            }
        }.joinToString("")

    /** A garbled token one edit from a glossary word takes that word's Arabic. */
    private fun fuzzyGlossary(token: String): String? {
        if (token.length < 3 || token in WORDS) return null
        val candidates = GLOSSARY.keys.filter { candidate ->
            candidate[0] == token[0] &&
                kotlin.math.abs(candidate.length - token.length) <= 1 &&
                editDistanceAtMostOne(token, candidate)
        }
        return candidates.singleOrNull()?.let { GLOSSARY[it] }
    }

    /**
     * Garbled or leftover Latin, any case: digit tokens ("r00t"), unknown
     * lowercase fragments ("uiiman", "ucdtc"), consonant runs ("Ancs"),
     * impossible vowel doublings, and common English words the translator
     * left behind. A pronounceable capitalised name and acronyms are kept.
     */
    private fun isGarbledLatin(token: String): Boolean {
        val lower = token.lowercase().trim('\'')
        if (lower in KEEP_LATIN) return false
        if (token.any { it.isDigit() }) return true
        if ("ii" in lower || "uu" in lower || "aa" in lower) return true
        if (consonantRun(lower) >= 3) return true
        val nameLike = token.length >= 2 && token[0].isUpperCase() &&
            token.drop(1).all { it.isLowerCase() } && vowelRatio(lower) >= 0.25
        if (nameLike && lower !in WORDS) return false
        if (lower in WORDS) return true
        return lower.length >= 2
    }

    /** Recurring display-lettering misreads, repaired before translation. */
    private val OCR_GARBLE: Map<String, String> = mapOf(
        "uiiman" to "human", "ucdtc" to "hearts", "ancs" to "hearts",
        "thedemon" to "the demon", "kng" to "king",
    )

    /** Common manhwa vocabulary: translated, never transliterated or left raw. */
    private val GLOSSARY: Map<String, String> = mapOf(
        "hero" to "بطل", "king" to "ملك", "queen" to "ملكة", "prince" to "أمير",
        "demon" to "شيطان", "feast" to "وليمة", "madness" to "الجنون",
        "root" to "جذوراً", "human" to "بشر", "heart" to "قلب", "hearts" to "قلوب",
        "sword" to "سيف", "blade" to "نصل", "magic" to "سحر", "guild" to "نقابة",
        "hunter" to "صياد", "warrior" to "محارب", "master" to "سيد", "lord" to "لورد",
        "god" to "إله", "dragon" to "تنين", "monster" to "وحش", "dungeon" to "زنزانة",
        "mana" to "مانا", "skill" to "مهارة", "level" to "مستوى", "quest" to "مهمة",
        "sect" to "طائفة", "clan" to "عشيرة", "emperor" to "إمبراطور",
        "battle" to "معركة", "war" to "حرب", "death" to "الموت", "blood" to "دم",
        "soul" to "روح", "spirit" to "روح", "shadow" to "ظل", "darkness" to "الظلام",
        "light" to "النور", "fate" to "القدر", "revenge" to "الانتقام",
        "victory" to "النصر", "defeat" to "الهزيمة", "power" to "القوة",
        "strength" to "القوة", "weak" to "ضعيف", "strong" to "قوي",
    )

    /** Arabic sound-outs of common words, corrected when the source has the word. */
    private val TRANSLITERATIONS: Map<String, Pair<String, String>> = mapOf(
        "هيرور" to ("hero" to "بطل"), "هيرو" to ("hero" to "بطل"),
        "كينج" to ("king" to "ملك"), "ديمون" to ("demon" to "شيطان"),
        "مادنس" to ("madness" to "الجنون"), "هيومان" to ("human" to "بشر"),
        "هارت" to ("heart" to "قلب"), "فيست" to ("feast" to "وليمة"),
        "سورد" to ("sword" to "سيف"), "ماجيك" to ("magic" to "سحر"),
        "هانتر" to ("hunter" to "صياد"), "جيلد" to ("guild" to "نقابة"),
    )

'''
write(CLEANUP, cleanup[:start] + new_guard + cleanup[end:])

# --- repairToken: digit slips repaired before dictionary checks ---
rep(
    CLEANUP,
    '        val match = Regex("""^([^A-Za-z\']*)([A-Za-z][A-Za-z\']*)([^A-Za-z\']*)$""").matchEntire(token)\n'
    '            ?: return token\n'
    '        val (prefix, core, suffix) = match.destructured\n'
    "        val lower = core.lowercase().trim('\\'')",
    '        val match = Regex("""^([^A-Za-z\']*)([A-Za-z][A-Za-z0-9\']*)([^A-Za-z0-9\']*)$""").matchEntire(token)\n'
    '            ?: return token\n'
    '        val (prefix, core, suffix) = match.destructured\n'
    "        val lower = digitRepair(core.lowercase().trim('\\''))\n"
    "        OCR_GARBLE[lower]?.let { return prefix + it + suffix }",
)

# --- Runner: guard the AI merge too, bump the AI tag ---
rep(
    RUNNER,
    """                        val merged = text.ifBlank { fastByOriginal[block.original].orEmpty() }""",
    """                        // The AI answer gets the same output guardrail as the free
                        // path: garbled Latin fragments and transliterated common
                        // words must not reach the page from either engine.
                        val merged = TranslateTextCleanup.guardOutput(
                            block.original,
                            text.ifBlank { fastByOriginal[block.original].orEmpty() },
                        )""",
)
rep(
    RUNNER,
    """    // ai3: r47 cleans OCR garble before either engine sees it, so a cached AI page
    // retranslates once on revisit instead of keeping garbled fragments forever.
    // Fast/pinned/CBZ keys stay; garbled loose fast pages are caught in hydrate.
    private fun aiTag(config: AiConfig): String = "ai3:${config.provider.name.lowercase()}:${config.model}\"""",
    """    // ai4: r48 guards the AI answer itself and detects garble in any case, so a
    // cached AI page retranslates once on revisit instead of keeping fragments
    // or transliterations forever. Fast/pinned/CBZ keys stay (chapter packing
    // keys on the fast tag); garbled loose fast pages are caught in hydrate.
    private fun aiTag(config: AiConfig): String = "ai4:${config.provider.name.lowercase()}:${config.model}\"""",
)


# --- Renderer: display-size text, blended patch, art-matched fill ---
rep(
    RENDERER,
    "import android.graphics.Bitmap",
    "import android.graphics.Bitmap\nimport android.graphics.BlurMaskFilter",
)
rep(
    RENDERER,
    """        // Every patch first: a patch can then never cover a translation drawn before it.
        if (fillBackground) {
            for (item in placed) {
                val patchLeft = max(0f, item.left - item.pad * 0.5f)
                val patchTop = max(0f, item.top - item.pad * 0.5f)
                val patchRight = min(output.width.toFloat(), item.right + item.pad * 0.5f)
                val patchBottom = min(output.height.toFloat(), item.bottom + item.pad * 0.5f)
                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                background.color = item.fillColor
                canvas.drawRoundRect(patchLeft, patchTop, patchRight, patchBottom, radius, radius, background)
            }
        }""",
    """        // Every patch first: a patch can then never cover a translation drawn before it.
        // The patch reaches past the text rect and its edge is feathered: a tight
        // rounded rect left the original white lettering showing at the corners
        // and a hard black slab against gradient art (Ahmed's MADNESS page).
        if (fillBackground) {
            for (item in placed) {
                val reach = item.pad * 1.5f
                val patchLeft = max(0f, item.left - reach)
                val patchTop = max(0f, item.top - reach)
                val patchRight = min(output.width.toFloat(), item.right + reach)
                val patchBottom = min(output.height.toFloat(), item.bottom + reach)
                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                val feather = max(4f, item.pad * 0.9f)
                background.color = item.fillColor
                background.maskFilter = BlurMaskFilter(feather, BlurMaskFilter.Blur.NORMAL)
                canvas.drawRoundRect(patchLeft, patchTop, patchRight, patchBottom, radius, radius, background)
                background.maskFilter = null
                val inset = feather * 0.5f
                canvas.drawRoundRect(
                    patchLeft + inset, patchTop + inset,
                    patchRight - inset, patchBottom - inset,
                    radius, radius, background,
                )
            }
        }""",
)
rep(
    RENDERER,
    "        var candidate = min(innerHeight * 0.8f * scale, MAX_TEXT_SIZE).coerceAtLeast(MIN_TEXT_SIZE)",
    """        // Display lettering fills its box: the old absolute 44px cap left Arabic
        // tiny inside a huge title block. The cap now scales with the box; the
        // fit check below still shrinks until the layout truly fits.
        val sizeCap = max(MAX_TEXT_SIZE, boxWidth * 0.22f)
        var candidate = min(innerHeight * 0.8f * scale, sizeCap).coerceAtLeast(MIN_TEXT_SIZE)""",
)
# sampler: art/gradient fallback to ring average excluding bright lettering
rep(
    RENDERER,
    """        val dominant = buckets.values.maxByOrNull { it[0] } ?: return@runCatching Color.WHITE
        val count = dominant[0].toInt()""",
    """        val dominant = buckets.values.maxByOrNull { it[0] } ?: return@runCatching Color.WHITE
        val totalVotes = buckets.values.sumOf { it[0] }
        // No colour dominates: this is artwork or a gradient, not a solid bubble.
        // A dominant-bucket patch came out pure black on red art; the ring's own
        // average (bright lettering excluded) matches the surroundings instead.
        if (dominant[0] * 100 < totalVotes * 35 && ringCount > 0) {
            return@runCatching Color.rgb(
                (ringRed / ringCount).toInt(),
                (ringGreen / ringCount).toInt(),
                (ringBlue / ringCount).toInt(),
            )
        }
        val count = dominant[0].toInt()""",
)
rep(
    RENDERER,
    """        // bucket -> [weighted count, red sum, green sum, blue sum]
        val buckets = HashMap<Int, LongArray>()""",
    """        // bucket -> [weighted count, red sum, green sum, blue sum]
        val buckets = HashMap<Int, LongArray>()
        var ringCount = 0L
        var ringRed = 0L
        var ringGreen = 0L
        var ringBlue = 0L""",
)
rep(
    RENDERER,
    """                    val bucket = buckets.getOrPut(key) { LongArray(4) }
                    bucket[0] += weight""",
    """                    if (!inside && red + green + blue < 600) {
                        ringCount++
                        ringRed += red
                        ringGreen += green
                        ringBlue += blue
                    }
                    val bucket = buckets.getOrPut(key) { LongArray(4) }
                    bucket[0] += weight""",
)
rep(CACHE, "const val RENDER_VERSION = 8", "const val RENDER_VERSION = 9")
need(RENDERER, "BlurMaskFilter")
need(RENDERER, "sizeCap")
need(CACHE, "RENDER_VERSION = 9")

rep(GRADLE, "versionCode = 1333", "versionCode = 1334")

need(CLEANUP, "fun guardOutput")
need(CLEANUP, "GLOSSARY")
need(CLEANUP, "consonantRun")
need(RUNNER, "TranslateTextCleanup.guardOutput(")
need(RUNNER, '"ai4:')
absent(RUNNER, '"ai3:')
print("r48 applied")
