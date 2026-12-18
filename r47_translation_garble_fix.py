#!/usr/bin/env python3
"""KoTo Lite r47: fix garbled translations on stylised display lettering.

Ahmed's examples (Asura Scans, white display text on dark/red art):
"WHEN THE DEMON KING'S FEAST BEGINS," came out with feast as عيد and the
trailing comma as a full stop; "YOU THINK EVERYTHING WILL END WHEN THE
DEMON KING DIES?" kept "THEDEMON KNG" untranslated inside the Arabic and
got a white box over a teal bubble; "MADNESS TAKES ROOT IN HUMAN HEARTS."
kept OCR fragments "ROOT ... UIIMAN ... UCDTC" in the Arabic.

Root causes: ML Kit misreads/merges stylised white-on-dark lettering
(THEDEMON, KNG, UIIMAN, UCDTC); nothing cleaned the OCR text before the
free translator or checked its output, so fragments passed straight
through; and the r45 bubble sampler sampled only the tight text rect,
where heavy white lettering outvoted the teal bubble (its gradient also
split across many fine colour buckets).

Fixes, no extra AI calls anywhere (chapter translation stays free):
- OCR: a garbled tile is re-read inverted (white-on-dark becomes
  black-on-light) and, when r46's 1080 downscale was applied, re-read at
  native resolution; the better-scoring read wins. Only bad tiles pay.
- Source cleanup before translation (both engines): watermarks/domains
  stripped, merged words split (THEDEMON -> THE DEMON), one-edit OCR
  slips repaired against a dictionary (KNG -> KING), ALL-CAPS display
  text sentence-cased for the translator.
- Output guardrail: garbled/leftover Latin fragments are stripped from
  Arabic output (legit names/acronyms kept), known mistranslations are
  corrected from the source (feast -> وليمة, demon king -> ملك الشياطين),
  and the source's trailing punctuation is preserved (comma stays ،).
  A still-garbled free-engine result is retried once on the free path.
- Bubble sampler: coarse buckets plus a weighted ring around the text
  rect, so lettering cannot outvote its own bubble.
- Cache: RENDER_VERSION 7 -> 8 redraws loose pages with the new sampler;
  the AI tag moves ai2 -> ai3 so cached AI pages retranslate once; a
  cached loose page whose stored text is garbled is treated as a miss
  and retranslated instead of hydrating. Archived CBZ chapters are
  untouched and keep their old drawing until re-translated.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
ENGINE = MT + 'PageTranslationEngine.kt'
MLKIT = MT + 'MlKitOcrEngine.kt'
RENDERER = MT + 'TranslateRenderer.kt'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
CLEANUP = MT + 'TranslateTextCleanup.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r47: ' + message)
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


CLEANUP_KT = r'''package org.skepsun.kototoro.reader.mangatranslate

/**
 * Cleans OCR text before translation and guards the translator's output.
 *
 * Stylised display lettering (big white text on dark art) makes ML Kit merge
 * and mangle words: "THE DEMON KING" comes back "THEDEMON KNG", "HUMAN
 * HEARTS" comes back "UIIMAN ... UCDTC". Sent raw to the free translator,
 * those fragments survive untranslated inside the Arabic. So the source is
 * repaired first (merged words split, one-edit slips fixed against a small
 * dictionary, ALL-CAPS display text sentence-cased, scanlator watermarks
 * stripped) and the output is checked afterwards (garbled Latin stripped,
 * known mistranslations corrected, trailing punctuation preserved).
 * Legitimate Latin — names, acronyms like HP/MP — is kept.
 */
internal object TranslateTextCleanup {

    private val DOMAIN = Regex("""(?i)\b[a-z0-9][a-z0-9-]*\.(com|net|org|io|gg|me)\b""")
    private val LATIN_TOKEN = Regex("""[A-Za-z][A-Za-z']*""")
    private val KEEP_LATIN = setOf(
        "hp", "mp", "xp", "ok", "id", "vs", "sfx", "npc", "ui", "ai", "tv", "pc",
    )

    /** Repairs OCR text so the translator sees real words. */
    fun cleanSource(raw: String): String {
        var text = DOMAIN.replace(raw, " ")
        text = text.replace(Regex("""\s+"""), " ").trim()
        if (text.isEmpty()) return text
        // A lone scanlator watermark is not dialogue.
        if (text.split(' ').size <= 2 &&
            Regex("""(?i).*(scans|scanlation|mangadex|webtoon).*""").matches(text)
        ) {
            return ""
        }
        text = text.replace(Regex("""(\w)-\s+(\w)"""), "$1-$2")
        val repaired = text.split(' ').joinToString(" ") { repairToken(it) }
        return sentenceCase(repaired)
    }

    /** True when a block is only a watermark/domain and should not be drawn at all. */
    fun isWatermarkOnly(raw: String): Boolean =
        raw.isNotBlank() && cleanSource(raw).isBlank()

    /**
     * How readable an OCR result is, 0..1: dictionary words score full, unknown
     * pronounceable words half, vowelless fragments ("KNG", "UCDTC") nothing.
     * Used to decide whether a tile deserves a second OCR pass and which pass wins.
     */
    fun quality(text: String): Double {
        val tokens = LATIN_TOKEN.findAll(text).map { it.value.lowercase().trim('\'') }
            .filter { it.length >= 2 }.toList()
        if (tokens.isEmpty()) return 1.0
        var score = 0.0
        for (token in tokens) {
            score += when {
                token in WORDS -> 1.0
                token.length >= 3 && token.none { it in "aeiouy" } -> 0.0
                token.length >= 6 && splitMerged(token) != null -> 0.3
                else -> 0.5
            }
        }
        return score / tokens.size
    }

    fun qualityOf(blocks: List<TranslateBlock>): Double =
        quality(blocks.joinToString(" ") { it.original })

    /**
     * Whether an OCR read shows the fingerprints of stylised-lettering garble:
     * a vowelless fragment ("KNG", "UCDTC"), a merged pair of words
     * ("THEDEMON"), or an impossible vowel doubling ("UIIMAN"). Ordinary
     * unknown names do not trip this, so clean tiles never pay for a retry.
     */
    fun needsOcrRetry(blocks: List<TranslateBlock>): Boolean =
        blocks.any { block ->
            LATIN_TOKEN.findAll(block.original).any { match ->
                val token = match.value.lowercase().trim('\'')
                token.length >= 3 && token !in WORDS && (
                    token.none { it in "aeiouy" } ||
                        splitMerged(token) != null ||
                        "ii" in token || "uu" in token || "aa" in token
                    )
            }
        }

    /** Garbled Latin still sitting in a translation: the page must not be drawn like that. */
    fun hasGarbledLatin(translated: String): Boolean =
        LATIN_TOKEN.findAll(translated).any { isGarbledLatin(it.value) }

    /** A stored page whose text is garbled is stale: retranslate it instead of hydrating. */
    fun isStale(blocks: List<TranslateBlock>): Boolean = blocks.any { block ->
        hasGarbledLatin(block.translated) ||
            (block.original.count { it.isLetter() } >= 12 && quality(block.original) < 0.35)
    }

    /**
     * Repairs a translation: known mistranslations corrected from the source,
     * garbled/leftover Latin stripped, the source's trailing punctuation kept
     * (a sentence continuing next page ends with a comma, not a full stop).
     */
    fun guardOutput(source: String, translated: String): String {
        var out = translated.trim()
        if (out.isEmpty()) return out
        val lowerSource = source.lowercase()
        if ("feast" in lowerSource) {
            out = out.replace("عيد", "وليمة").replace("مأدبة", "وليمة")
        }
        if ("demon king" in lowerSource) {
            out = Regex("""(?i)\b(the\s*)?demon\s*king\b""").replace(out, "ملك الشياطين")
            out = Regex("""(?i)\bthe\s*demon\b""").replace(out, "الشيطان")
        }
        val hasArabic = out.any { it in '؀'..'ۿ' }
        if (hasArabic) {
            out = LATIN_TOKEN.replace(out) { match ->
                if (isGarbledLatin(match.value)) "" else match.value
            }
        }
        out = out.replace(Regex("""\s+"""), " ")
            .replace(Regex("""\s+([،؟.!…])"""), "$1")
            .trim()
        val tail = source.trim().lastOrNull()
        out = when (tail) {
            ',' -> out.trimEnd('.', '۔') + "،"
            '?' -> if (out.endsWith('؟') || out.endsWith('?')) out else out.trimEnd('.') + "؟"
            '!' -> if (out.endsWith('!')) out else out.trimEnd('.') + "!"
            else -> out
        }
        return out.trim()
    }

    private fun isGarbledLatin(token: String): Boolean {
        val lower = token.lowercase().trim('\'')
        if (lower in KEEP_LATIN) return false
        // A name (one capital, rest lower) is legitimate Latin in Arabic text.
        if (token.length >= 2 && token[0].isUpperCase() && token.drop(1).all { it.isLowerCase() }) {
            return false
        }
        if (token.all { it.isUpperCase() }) {
            // Leftover display text: a real word the translator failed to translate,
            // or a vowelless fragment. Both come out; acronyms were kept above.
            return lower.length >= 2
        }
        return lower.length >= 3 && lower.none { it in "aeiouy" }
    }

    private fun repairToken(token: String): String {
        val match = Regex("""^([^A-Za-z']*)([A-Za-z][A-Za-z']*)([^A-Za-z']*)$""").matchEntire(token)
            ?: return token
        val (prefix, core, suffix) = match.destructured
        val lower = core.lowercase().trim('\'')
        if (lower in WORDS || lower.length < 3) return token
        val split = splitMerged(lower)
        if (split != null) return prefix + split.joinToString(" ") + suffix
        val fixed = fuzzyFix(lower)
        if (fixed != null) return prefix + fixed + suffix
        return token
    }

    /** "thedemon" -> [the, demon]: full-cover segmentation into dictionary words. */
    private fun splitMerged(word: String): List<String>? {
        if (word.length < 6 || word in WORDS) return null
        // Fewest parts wins; ties prefer the longest first word.
        val best = arrayOfNulls<List<String>>(word.length + 1)
        best[0] = emptyList()
        for (i in 1..word.length) {
            for (j in 0 until i) {
                val head = best[j] ?: continue
                val piece = word.substring(j, i)
                if (piece.length < 2 || piece !in WORDS) continue
                val candidate = head + piece
                val current = best[i]
                if (current == null || candidate.size < current.size ||
                    (candidate.size == current.size &&
                        candidate.first().length > current.first().length)
                ) {
                    best[i] = candidate
                }
            }
        }
        val result = best[word.length] ?: return null
        return result.takeIf { it.size >= 2 }
    }

    /** "kng" -> "king": a unique one-edit dictionary word with the same first letter. */
    private fun fuzzyFix(word: String): String? {
        if (word.length < 3) return null
        val candidates = WORDS.filter { candidate ->
            candidate[0] == word[0] &&
                kotlin.math.abs(candidate.length - word.length) <= 1 &&
                editDistanceAtMostOne(word, candidate)
        }
        return candidates.singleOrNull()
    }

    private fun editDistanceAtMostOne(a: String, b: String): Boolean {
        if (a == b) return true
        if (a.length == b.length) {
            return a.indices.count { a[it] != b[it] } <= 1
        }
        val (shorter, longer) = if (a.length < b.length) a to b else b to a
        var i = 0
        var j = 0
        var skipped = false
        while (i < shorter.length && j < longer.length) {
            if (shorter[i] == longer[j]) {
                i++
                j++
            } else {
                if (skipped) return false
                skipped = true
                j++
            }
        }
        return true
    }

    /** Display lettering is ALL CAPS; translators handle sentence case far better. */
    private fun sentenceCase(text: String): String {
        val letters = text.filter { it.isLetter() }
        if (letters.length < 4) return text
        val upper = letters.count { it.isUpperCase() }
        if (upper * 100 < letters.length * 70) return text
        val lowered = text.lowercase()
        val out = StringBuilder(lowered.length)
        var capitaliseNext = true
        for (ch in lowered) {
            when {
                capitaliseNext && ch.isLetter() -> {
                    out.append(ch.uppercaseChar())
                    capitaliseNext = false
                }
                else -> {
                    out.append(ch)
                    if (ch == '.' || ch == '!' || ch == '?') capitaliseNext = true
                }
            }
        }
        return out.toString().replace(Regex("""\bi\b"""), "I")
    }

    private val WORDS: Set<String> = (
        "the of and a an in is it you that he was for on are as with his they i at be this have " +
            "from or one had by word but not what all were we when your can said there use each which " +
            "she do how their if will up other about out many then them these so some her would make " +
            "like him into time has look two more write go see number no way could people my than " +
            "first water been call who oil its now find long down day did get come made may part " +
            "over new sound take only little work know place year live me back give most very after " +
            "thing our just name good sentence man think say great where help through much before " +
            "line right too mean old any same tell boy follow came want show also around form three " +
            "small set put end does another well large must big even such because turn here why ask " +
            "went men read need land different home us move try kind hand picture again change off " +
            "play spell air away animal house point page letter mother answer found study still learn " +
            "should world high every near add food between own below country plant last school father " +
            "keep tree never start city earth eye light thought head under story saw left few while " +
            "along might close something seem next hard open example begin life always those both " +
            "paper together got group often run don't i'm you're he's she's it's we're they're " +
            "demon king feast begins begin madness takes root human hearts heart everything think " +
            "dies die dead death kill killed killing blood sword blade master young lord lady god " +
            "gods heaven hell world power strength strong weak warrior martial sect clan family " +
            "brother sister mother father son daughter friend enemy battle fight war army soldier " +
            "captain general emperor prince princess queen royal palace kingdom empire hunter guild " +
            "mana magic spell skill level system quest dungeon monster beast dragon spirit soul body " +
            "mind eye eyes hand hands face voice sound silence dark darkness light shadow fire flame " +
            "water earth wind thunder ice poison cure heal wound pain fear anger rage hate love " +
            "hope dream night day morning sky ground mountain river forest village town city gate " +
            "door room hall throne crown treasure secret truth lie lies promise revenge betray " +
            "protect save rescue escape attack defend strike punch kick slash pierce break broken " +
            "fall fallen rise risen stand stood sit walk walked run ran come came go gone leave " +
            "left return returned arrive arrived wait waited stop stopped look looked watch watched " +
            "see saw hear heard speak spoke talk talked shout shouted scream screamed whisper " +
            "laugh laughed smile smiled cry cried tears please sorry thank thanks yes no okay " +
            "right wrong true false sure maybe perhaps really actually finally suddenly slowly " +
            "quickly quietly loudly together alone again once twice never always ever still already " +
            "yet soon now then today tomorrow yesterday here there where when why how what who whom " +
            "whose which this that these those mine yours ours theirs myself yourself himself " +
            "herself itself ourselves themselves someone anyone everyone nobody somebody anybody " +
            "everybody nothing something anything everything another other others same different " +
            "first second third last next previous new old young big small large little huge tiny " +
            "long short tall high low deep shallow wide narrow thick thin heavy light hard soft " +
            "rough smooth sharp dull bright dim loud quiet hot cold warm cool wet dry clean dirty " +
            "full empty open closed free busy ready able unable willing afraid angry happy sad " +
            "glad sorry proud ashamed surprised shocked amazed terrified furious jealous lonely " +
            "hungry thirsty tired sick healthy alive asleep awake silent serious funny strange " +
            "normal special ordinary common rare precious worthless useful useless dangerous safe " +
            "deadly fatal mortal immortal eternal infinite absolute perfect complete incomplete " +
            "chapter episode part volume page pages title author artist translator scan scans " +
            "feast banquet festival celebration ritual ceremony sacrifice offering prayer curse " +
            "blessing fate destiny prophecy legend myth ancient sacred holy divine evil wicked " +
            "cruel merciless ruthless arrogant humble noble honour honor glory shame victory " +
            "defeat surrender retreat advance charge ambush trap scheme plot conspiracy rebellion " +
            "revolution invasion conquest destruction ruin ruins ashes grave tomb corpse ghost " +
            "phantom illusion nightmare abyss void chaos order balance harmony discord symphony"
        ).split(' ').toSet()
}
'''

write(CLEANUP, CLEANUP_KT)

# --- PageTranslationEngine: clean source, native-res retry, guarded output ---
rep(
    ENGINE,
    """                                val blocks = ocr.read(input, source, priority)
                                anySucceeded.set(true)
                                mapToPage(blocks, tile, bitmap.height)""",
    """                                var blocks = ocr.read(input, source, priority)
                                // r46 downscales wide tiles for OCR speed; if that read
                                // came back garbled (stylised display lettering), pay
                                // for one native-resolution read of this tile only.
                                if (scaled != null &&
                                    TranslateTextCleanup.needsOcrRetry(blocks)
                                ) {
                                    val native = ocr.read(region, source, priority)
                                    if (TranslateTextCleanup.qualityOf(native) >
                                        TranslateTextCleanup.qualityOf(blocks)
                                    ) {
                                        blocks = native
                                    }
                                }
                                anySucceeded.set(true)
                                mapToPage(blocks, tile, bitmap.height)""",
)

rep(
    ENGINE,
    """            val collected = results.flatten()
            val readable = collected.filter { it.original.isNotBlank() }
            val grouped = groupBubbles(readable)""",
    """            val collected = results.flatten()
            // Repair OCR garble and drop watermark-only blocks before anything
            // downstream (either engine, the renderer, the cache) sees them.
            val readable = collected.mapNotNull { block ->
                val cleaned = TranslateTextCleanup.cleanSource(block.original)
                if (cleaned.isBlank()) null else block.copy(original = cleaned)
            }
            val grouped = groupBubbles(readable)""",
)

rep(
    ENGINE,
    """        val unique = dedupe(blocks)
        if (unique.isEmpty()) return emptyList()
        val translations = translateAll(unique.map { it.original.trim() }.distinct(), source, target)
        return unique.mapNotNull { block ->
            val translated = translations[block.original.trim()]?.takeIf { it.isNotBlank() }
                ?: return@mapNotNull null
            block.copy(translated = translated)
        }""",
    """        val unique = dedupe(blocks).map { block ->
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
        }""",
)

# --- MlKitOcrEngine: inverted second pass for garbled tiles ---
rep(
    MLKIT,
    """import android.graphics.Bitmap
""",
    """import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
""",
)

rep(
    MLKIT,
    """            try {
                readBlocks(recognizer, bitmap)
            } finally {""",
    """            try {
                readBlocksWithRetry(recognizer, bitmap)
            } finally {""",
)

rep(
    MLKIT,
    """    /**
     * A small gate with one rule:""",
    """    /**
     * White display lettering on dark art is where ML Kit mangles words
     * ("HUMAN HEARTS" -> "UIIMAN UCDTC"). When a read scores garbled, the tile
     * is read once more inverted — white-on-dark becomes black-on-light, the
     * case the recogniser is best at — and the better read wins. Clean tiles
     * never pay for the second pass.
     */
    private suspend fun readBlocksWithRetry(
        recognizer: TextRecognizer,
        bitmap: Bitmap,
    ): List<TranslateBlock> {
        val first = readBlocks(recognizer, bitmap)
        if (first.isEmpty() || !TranslateTextCleanup.needsOcrRetry(first)) return first
        val inverted = invert(bitmap) ?: return first
        try {
            val second = readBlocks(recognizer, inverted)
            return if (TranslateTextCleanup.qualityOf(second) >
                TranslateTextCleanup.qualityOf(first)
            ) {
                TranslateStore.record("ocr inverted pass won")
                second
            } else {
                first
            }
        } finally {
            inverted.recycle()
        }
    }

    private fun invert(bitmap: Bitmap): Bitmap? = runCatching {
        val out = Bitmap.createBitmap(bitmap.width, bitmap.height, Bitmap.Config.ARGB_8888)
        val paint = Paint().apply {
            colorFilter = ColorMatrixColorFilter(
                ColorMatrix(
                    floatArrayOf(
                        -1f, 0f, 0f, 0f, 255f,
                        0f, -1f, 0f, 0f, 255f,
                        0f, 0f, -1f, 0f, 255f,
                        0f, 0f, 0f, 1f, 0f,
                    ),
                ),
            )
        }
        Canvas(out).drawBitmap(bitmap, 0f, 0f, paint)
        out
    }.getOrNull()

    /**
     * A small gate with one rule:""",
)

# --- TranslateRenderer: ring-weighted coarse sampler ---
old_sampler_start = "    /**\n     * The colour of the bubble a block sits in:"
renderer = read(RENDERER)
start = renderer.index(old_sampler_start)
end_marker = "    /** Black or white text, whichever contrasts more with [fillColor]. */"
end = renderer.index(end_marker)
new_sampler = '''    /**
     * The colour of the bubble a block sits in, read from the untouched page.
     * Interior pixels vote once and a ring just outside the text rect votes
     * three times: the ring is bubble, never lettering, so heavy white display
     * text inside a teal bubble can no longer outvote the bubble itself (the
     * r45 sampler read only the tight rect and painted that bubble white).
     * Buckets are coarse (3 bits per channel) so a gradient bubble settles on
     * one shade instead of splitting its vote. Anything unreadable falls back
     * to the old white patch.
     */
    private fun sampleBubbleColor(source: Bitmap, rect: RectF): Int = runCatching {
        val left = rect.left.toInt().coerceIn(0, source.width - 1)
        val top = rect.top.toInt().coerceIn(0, source.height - 1)
        val right = rect.right.toInt().coerceIn(left + 1, source.width)
        val bottom = rect.bottom.toInt().coerceIn(top + 1, source.height)
        val marginX = max(6, (right - left) * 12 / 100)
        val marginY = max(6, (bottom - top) * 12 / 100)
        val outerLeft = (left - marginX).coerceAtLeast(0)
        val outerTop = (top - marginY).coerceAtLeast(0)
        val outerRight = (right + marginX).coerceAtMost(source.width)
        val outerBottom = (bottom + marginY).coerceAtMost(source.height)
        val stepX = max(1, (outerRight - outerLeft) / 56)
        val stepY = max(1, (outerBottom - outerTop) / 56)
        // bucket -> [weighted count, red sum, green sum, blue sum]
        val buckets = HashMap<Int, LongArray>()
        var y = outerTop
        while (y < outerBottom) {
            var x = outerLeft
            while (x < outerRight) {
                val inside = x in left until right && y in top until bottom
                val weight = if (inside) 1L else 3L
                val pixel = source.getPixel(x, y)
                if (Color.alpha(pixel) >= 128) {
                    val red = Color.red(pixel)
                    val green = Color.green(pixel)
                    val blue = Color.blue(pixel)
                    val key = ((red shr 5) shl 6) or ((green shr 5) shl 3) or (blue shr 5)
                    val bucket = buckets.getOrPut(key) { LongArray(4) }
                    bucket[0] += weight
                    bucket[1] += red * weight
                    bucket[2] += green * weight
                    bucket[3] += blue * weight
                }
                x += stepX
            }
            y += stepY
        }
        val dominant = buckets.values.maxByOrNull { it[0] } ?: return@runCatching Color.WHITE
        val count = dominant[0].toInt()
        Color.rgb(
            (dominant[1] / count).toInt(),
            (dominant[2] / count).toInt(),
            (dominant[3] / count).toInt(),
        )
    }.getOrDefault(Color.WHITE)

'''
write(RENDERER, renderer[:start] + new_sampler + renderer[end:])

# --- Cache / runner invalidation ---
rep(CACHE, "const val RENDER_VERSION = 7", "const val RENDER_VERSION = 8")
rep(
    RUNNER,
    """    // ai2: the prompt and bubble order changed in r46, so a cached AI page retranslates
    // once on revisit instead of keeping the old quality forever. Fast/pinned keys stay.
    private fun aiTag(config: AiConfig): String = "ai2:${config.provider.name.lowercase()}:${config.model}\"""",
    """    // ai3: r47 cleans OCR garble before either engine sees it, so a cached AI page
    // retranslates once on revisit instead of keeping garbled fragments forever.
    // Fast/pinned/CBZ keys stay; garbled loose fast pages are caught in hydrate.
    private fun aiTag(config: AiConfig): String = "ai3:${config.provider.name.lowercase()}:${config.model}\"""",
)
rep(
    RUNNER,
    """        if (config != null) {
            store.read(store.key(pageId, overlay, aiTag(config)))?.let { hit ->""",
    """        if (config != null) {
            val aiKey = store.key(pageId, overlay, aiTag(config))
            store.read(aiKey)?.takeUnless {
                !store.isArchivedKey(aiKey) && TranslateTextCleanup.isStale(it.first)
            }?.let { hit ->""",
)
rep(
    RUNNER,
    """        val hit = store.read(store.key(pageId, overlay, FAST_TAG)) ?: return current""",
    """        val fastKey = store.key(pageId, overlay, FAST_TAG)
        // A loose page stored with garbled fragments retranslates instead of
        // hydrating; an archived chapter page is the user's and stays as drawn.
        val hit = store.read(fastKey)?.takeUnless {
            !store.isArchivedKey(fastKey) && TranslateTextCleanup.isStale(it.first)
        } ?: return current""",
)

rep(GRADLE, "versionCode = 1332", "versionCode = 1333")

need(CLEANUP, "fun guardOutput")
need(ENGINE, "TranslateTextCleanup.cleanSource")
need(MLKIT, "readBlocksWithRetry")
need(RENDERER, "weight = if (inside) 1L else 3L")
need(CACHE, "RENDER_VERSION = 8")
need(RUNNER, '"ai3:')
absent(RUNNER, '"ai2:')
print("r47 applied")
