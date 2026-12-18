#!/usr/bin/env python3
"""KoTo Lite r63 part B (translation only): duplicated clauses,
"busier" sounded out, and r62 actually triggering.

Audit of r62 first, because Ahmed tested a fresh chapter and said
"مفيش اي اختلاف نهائي" (no difference at all). r62 WAS on the
whole-chapter path he uses -- translateChapterPages builds the
TranslateSession (deferReview/allowAiReview), passes it through
translateOnePage/runPage into translateBlocks, reviews before packing,
and OCR crop retries run in the shared MlKit read. It was invisible for
plainer reasons:

- TRANSLATION_VERSION was deliberately not bumped (stayed 4), so any
  loose/pinned page translated since r50 counted as current, and an
  archived CBZ page counts as current whatever the version (his
  finished chapters are his). Reader prefetch alone can mean a
  "fresh" chapter's first pages were already loose on disk.
- The suspicious-only review could not see the errors he actually
  gets. TranslateQuality.THRESHOLD was 4 and every signal was
  structural (blank, Latin/Hangul leftovers, placeholder, dropped
  number, severe truncation). Fluent-but-wrong Arabic scores 0:
  "بوسيير وبوسيير" scored 0, the duplicated Bonta clause scored 0.
  The AI half also never runs when the engine is set to FAST or no key
  is configured, and the Google half asks the same engine again and
  only keeps a strictly better score.
- Name memory is near-invisible by construction: a name must be
  protected on two distinct pages first, and the spelling it then
  preserves is the same deterministic transliteration the strong
  signals already produced. It only shows when a name later loses
  every signal.
- Scene context prefixes the numbered Google block, but gtx
  translates numbered lines almost independently; the first pages of
  a 3-worker chapter race each other, and a previous page that was
  already on disk contributed nothing (pagesRead was never seeded).
- OCR crop retries: quality < 0.75 (one unknown name in a 3-word line
  is exactly 0.75, so it did not trip), small = <= 26 px, and
  acceptance needed a 0.10 quality jump or a 0.08 ML Kit confidence
  gain -- impossible for a real-word misread when the Play services
  build reports no confidence. Clean-looking wrong text sailed past.

The two screenshot bugs, concretely:

- "في الوقت الحاضر، أصبح العالم بوسيير وبوسيير": busier was
  name-protected and transliterated by our own transliterateName
  (ب+و+س+ي+ي+ر). isCommonWord only tried the -er stem "busi", never
  busy (y -> i was handled for -ies only), and
  repeatedNameCandidates counted OCCURRENCES, so "busier and busier"
  in one bubble was a "repeated name" -- a strong signal. Hotter,
  thinner, nicer, crazier, gentler had the same hole (doubled
  consonant / silent e / y -> i stems).
- "لكن لا يزال الشيء المهم الآن هو الدليل الذي حصلت عليه من بونتا.
  حصلت من بونتا": a duplicated tail, not Google inventing text and
  not r62 context leaking (parseNumbered is strict on count and
  order and the prefix offset is right; a leak would shift whole
  bubbles). The pronoun gives it away: عليه appears only inside the
  relative clause, so the SOURCE carried the tail twice, or two
  overlapping blocks did. Tiles overlap 4% of a step each side; a
  bubble on a seam is read whole by one tile and as its last lines by
  the next. PageTranslationEngine.dedupe only calls containment a
  duplicate when the short read is >= 55% of the long one (a one-line
  tail is not), groupBubbles can also join the two reads into one
  block, and the renderer's Group.text dedupe is exact letter
  containment -- "حصلتمنبونتا" is not inside "حصلتعليهمبنبونتا",
  so the fragment was appended. The old dedupeClauses could not help
  either: it needed >= 3 words of length >= 3, and "حصلت من بونتا"
  has two. A second real duplication class: viaGtx keyed a single
  text's segments by their original text, so a sentence gtx returned
  twice was concatenated under its first key (doubled in one bubble,
  missing from the other).

What r63 part B does (text level only; grouping/rendering geometry is
the other half of r63, untouched here):

- One duplicate rule used at every level: a fragment of >= 3 tokens
  whose words are a subsequence of what came before (pronoun/glue
  differences allowed), an exact repeat of >= 4 tokens, or a
  near-repeat sharing >= 4 content words and the same ending.
  Applied to the OCR source in cleanSource (single block, with or
  without the period), to the Arabic in guardOutput, and to
  overlapping blocks before translation (the seam tail, >= 50% of
  the smaller box overlapping, so a legit neighbouring bubble is
  never eaten). Intentional repetition survives: exclamatory or
  question sentences are never deduped ("أسرع، أسرع!!!", "سأقتلك!
  سأقتلك!"), repeats of <= 2 tokens stay, a tail must be shorter
  than what it repeats and must not hang off a connector, so
  "busier and busier" / "أكثر انشغالا وأكثر انشغالا" / "faster and
  faster and faster" stay whole. A sentence with a new content word
  is not a fragment ("...from the king. ...from the queen." stays).
- viaGtx joins a single text's segments in order instead of keying
  them by original text.
- Morphology stems checked against the frequent-word list:
  -ier/-iest/-ily/-iness/-ied/-ies restore y, -er/-est/-ing/-ed/-ly/
  -ness/-ment/-es/-s try the stem, stem+e, undoubled consonant and
  i -> y, -ying -> -ie. No blanket -er/-ier ban, so Xavier/Vander
  shaped names stay candidates; Franken/Zahara/Bonta unchanged.
  repeatedNameCandidates counts distinct bubbles, not occurrences,
  so a comparative said twice in one bubble is never a name.
- Sounded-out post-check: a common English word (>= 5 letters) whose
  own transliterateName spelling sits in the Arabic answer is a
  semantic error, so the bubble retries unprotected and scores as
  suspicious. A loanword false positive (camera/كاميرا) costs one
  retry, never the text: a candidate is only kept when better.
- r62 triggers: TRANSLATION_VERSION 4 -> 5 (loose/pinned pages
  retranslate once; archived CBZ chapters still keep their text
  until he translates them again -- deleting his finished chapters
  to force a test would be worse), review threshold 4 -> 3 with
  duplicated-clause and sounded-out signals worth 5, chapter context
  seeded from pages already on disk, OCR crop trigger quality < 0.85
  and small <= 30 px with acceptance a 0.08 quality jump or 0.05
  confidence gain (still: no quality drop, comparable length, caps
  and budgets unchanged).
- A small idiom normalisation in the existing contextCorrections:
  heebie-jeebies (الهيبي الجيبي) and a few equally literal traps
  become plain English before translation, with an Arabic belt in
  phraseCorrections if one slips through.

Unchanged: whole chapters stay on the free keyless engine (the only
AI a chapter sees is r62's suspicious-only configured-AI review, and
still not when the engine is FAST), Gemini kept for reader pages,
فصحى, English/Korean source, no new dependency, versionCode and
manga_build.sh untouched (integration owns those).
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
CLEANUP = MT + 'TranslateTextCleanup.kt'
ENGINE = MT + 'PageTranslationEngine.kt'
GOOGLE = MT + 'GoogleTranslateClient.kt'
CACHE = MT + 'TranslateCache.kt'
MEMORY = MT + 'TranslateMemory.kt'
RUNNER = MT + 'TranslateRunner.kt'
OCR = MT + 'MlKitOcrEngine.kt'


def die(message):
    print('r63: ' + message)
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


if 'hasSoundedOutCommonWord' in read(CLEANUP):
    print('r63: translation fixes already applied, nothing to do')
    sys.exit(0)

# --------------------------------------------------------------- idioms
# Plain English before translation, in the existing context-correction
# list. Only idioms whose literal reading is nonsense and whose plain
# replacement fits the same grammar slot.
rep(CLEANUP, '''            Regex("(?i)\\\\bmain\\\\s+duck\\\\b") to "main deck",
''', '''            // Idioms the free engine sounds out or reads literally
            // (heebie-jeebies -> الهيبي الجيبي): plain English first.
            Regex("(?i)\\\\bthe\\\\s+heebie[-\\\\s]+jeebies\\\\b") to "a creepy feeling",
            Regex("(?i)\\\\bheebie[-\\\\s]+jeebies\\\\b") to "a creepy feeling",
            Regex("(?i)\\\\ba\\\\s+piece\\\\s+of\\\\s+cake\\\\b") to "very easy",
            Regex("(?i)\\\\bbreak\\\\s+a\\\\s+leg\\\\b") to "good luck",
            Regex("(?i)\\\\bunder\\\\s+the\\\\s+weather\\\\b") to "feeling sick",
            Regex("(?i)\\\\bspilled\\\\s+the\\\\s+beans\\\\b") to "revealed the secret",
            Regex("(?i)\\\\bspill(s)?\\\\s+the\\\\s+beans\\\\b") to "reveal$1 the secret",
            Regex("(?i)\\\\bonce\\\\s+in\\\\s+a\\\\s+blue\\\\s+moon\\\\b") to "very rarely",
            Regex("(?i)\\\\brain(ing)?\\\\s+cats\\\\s+and\\\\s+dogs\\\\b") to "rain$1 heavily",
            Regex("(?i)\\\\bcost(s)?\\\\s+an\\\\s+arm\\\\s+and\\\\s+a\\\\s+leg\\\\b") to "cost$1 a fortune",
            Regex("(?i)\\\\bgot\\\\s+cold\\\\s+feet\\\\b") to "lost courage",
            Regex("(?i)\\\\bget(s)?\\\\s+cold\\\\s+feet\\\\b") to "lose$1 courage",
            Regex("(?i)\\\\bon\\\\s+cloud\\\\s+nine\\\\b") to "extremely happy",
            Regex("(?i)\\\\bmain\\\\s+duck\\\\b") to "main deck",
''')

# Arabic belt, if an idiom reached the translator anyway (AI page, an
# OCR shape the source rule missed).
rep(CLEANUP, '''        var out = translated
        if ("stop this now" in source && "أوقف" !in out) {
''', '''        var out = translated
        if ("هيبي" in out && "جيبي" in out) {
            out = out.replace(Regex("الهيبي\\\\s+الجيبي|هيبي\\\\s+جيبي|الهيبي|الجيبي"), "شعور مزعج")
        }
        if ("stop this now" in source && "أوقف" !in out) {
''')

# ------------------------------------------- source-level deduplication
rep(CLEANUP, '''        val repaired = contextCorrections(text.split(' ').joinToString(" ") { repairToken(it) })
''', '''        // A bubble on a tile seam can carry its last lines twice in one
        // block ("...the evidence I got from Bonta. I got from Bonta."):
        // the translator must never see the tail twice.
        val repaired = dedupeClauses(
            contextCorrections(text.split(' ').joinToString(" ") { repairToken(it) }),
        )
''')

# ------------------------------------- repeated names: distinct bubbles
rep(CLEANUP, '''    /** Unknown name-shaped words used more than once on the page. */
    fun repeatedNameCandidates(texts: List<String>): Set<String> {
        val counts = HashMap<String, Int>()
        for (text in texts) {
            for (match in LATIN_TOKEN.findAll(text)) {
                val lower = match.value.lowercase().trim('\\'')
                if (isNameCandidate(lower)) {
                    counts[lower] = (counts[lower] ?: 0) + 1
                }
            }
        }
        return counts.filterValues { it >= 2 }.keys
    }
''', '''    /**
     * Unknown name-shaped words used in more than one bubble on the page.
     * Bubbles, not occurrences: "busier and busier" in one bubble is a
     * comparative said twice, and counting occurrences made it a
     * "repeated name" that came back بوسيير.
     */
    fun repeatedNameCandidates(texts: List<String>): Set<String> {
        val counts = HashMap<String, Int>()
        for (text in texts) {
            val seen = LATIN_TOKEN.findAll(text)
                .map { it.value.lowercase().trim('\\'') }.toSet()
            for (lower in seen) {
                if (isNameCandidate(lower)) {
                    counts[lower] = (counts[lower] ?: 0) + 1
                }
            }
        }
        return counts.filterValues { it >= 2 }.keys
    }
''')

# ------------------------------------------------------- morphology stems
rep(CLEANUP, '''        val stems = ArrayList<String>()
        when {
            lower.endsWith("ies") && lower.length > 4 ->
                stems.add(lower.dropLast(3) + "y")
            lower.endsWith("es") && lower.length > 3 -> stems.add(lower.dropLast(2))
            lower.endsWith("s") && lower.length > 3 -> stems.add(lower.dropLast(1))
        }
        for (suffix in listOf("ing", "ed")) {
            if (lower.endsWith(suffix) && lower.length > suffix.length + 2) {
                val stem = lower.dropLast(suffix.length)
                stems.add(stem)
                stems.add(stem + "e")
                if (stem.length >= 2 && stem.last() == stem[stem.length - 2]) {
                    stems.add(stem.dropLast(1))
                }
            }
        }
        for (suffix in listOf("ly", "er", "est", "ness", "ment", "ments")) {
            if (lower.endsWith(suffix) && lower.length > suffix.length + 2) {
                stems.add(lower.dropLast(suffix.length))
            }
        }
        return stems.any { it in COMMON_WORDS || it in WORDS }
''', '''        // Every stem English morphology can hide a frequent word under,
        // checked against the list rather than banned by suffix: a blanket
        // -er/-ier ban would lose Xavier and Vander, while busier (busi,
        // never busy) was name-protected and sounded out بوسيير because
        // y -> i was only restored for -ies.
        val stems = LinkedHashSet<String>()
        fun addStem(stem: String) {
            if (stem.length < 2) return
            stems.add(stem)
            // nicer/gentler/closing: the silent e the suffix ate.
            stems.add(stem + "e")
            // bigger/hotter/running/stopped: doubled final consonant.
            if (stem.length >= 3 && stem.last() == stem[stem.length - 2] &&
                stem.last() !in "aeiou"
            ) {
                stems.add(stem.dropLast(1))
            }
            // A y that turned i in front of the suffix.
            if (stem.endsWith("i")) stems.add(stem.dropLast(1) + "y")
        }
        // busier/busiest/happily/happiness/studied/tries: y -> i first.
        for (suffix in listOf("iest", "ier", "ily", "iness", "ied", "ies")) {
            if (lower.endsWith(suffix) && lower.length > suffix.length + 1) {
                stems.add(lower.dropLast(suffix.length) + "y")
            }
        }
        for (suffix in listOf(
            "ing", "ed", "est", "er", "ly", "ness", "ment", "ments", "es", "s",
        )) {
            if (lower.endsWith(suffix) && lower.length > suffix.length + 2) {
                addStem(lower.dropLast(suffix.length))
            }
        }
        // lying/dying hide lie/die.
        if (lower.endsWith("ying") && lower.length > 5) {
            stems.add(lower.dropLast(4) + "ie")
        }
        return stems.any { it in COMMON_WORDS || it in WORDS }
''')

# ---------------------------------------------- sounded-out post-check
rep(CLEANUP, '''            ("skull" in lower && "مهارتك" in answer) ||
            hasTransliteratedCommonWord(lower, answer)
''', '''            ("skull" in lower && "مهارتك" in answer) ||
            hasTransliteratedCommonWord(lower, answer) ||
            hasSoundedOutCommonWord(lower, answer)
''')

# --------------------------------- the one duplicate rule, every level
OLD_DEDUPE = '''    /**
     * Drops a sentence that mostly repeats an earlier one — what garble
     * stripping leaves behind ("...قدمته لك. هذا تعجب من الجزء الذي قدمته لك.").
     */
    private fun dedupeClauses(text: String): String {
        val sentences = text.split(Regex("""(?<=[.!؟…])\\s+""")).filter { it.isNotBlank() }
        if (sentences.size < 2) return text
        val kept = ArrayList<String>()
        for (sentence in sentences) {
            val words = sentence.split(' ').map { it.trim('.', '،', '؟', '!') }
                .filter { it.length >= 3 }.toSet()
            val duplicate = words.size >= 3 && kept.any { earlier ->
                val earlierWords = earlier.split(' ')
                    .map { it.trim('.', '،', '؟', '!') }.filter { it.length >= 3 }.toSet()
                words.count { it in earlierWords } * 2 >= words.size
            }
            if (!duplicate) kept.add(sentence)
        }
        return kept.joinToString(" ")
    }
'''

NEW_DEDUPE = r'''    /**
     * A common English word sounded out in Arabic, whoever did it: our own
     * name protection (busier -> بوسيير) or the engine. The spelling to
     * look for is the one [transliterateName] itself produces, so a word
     * we protected by mistake is always caught. Five letters and a whole
     * answer token (و/ف/ال prefixes allowed) keep real Arabic out of it,
     * and a loanword false positive (camera/كاميرا) only costs a retry:
     * a candidate answer is kept only when it scores better.
     */
    private fun hasSoundedOutCommonWord(source: String, answer: String): Boolean {
        val answerTokens = clauseTokens(answer)
        if (answerTokens.isEmpty()) return false
        return LATIN_TOKEN.findAll(source)
            .map { it.value.lowercase().trim('\'') }.distinct()
            .any { word ->
                if (word.length < 5 || word in NAME_TRANSLIT || !isCommonWord(word)) {
                    false
                } else {
                    val sounded = normaliseToken(transliterateName(word))
                    sounded.length >= 4 && answerTokens.any { token ->
                        token == sounded ||
                            token.removePrefix("ال") == sounded ||
                            token.removePrefix("و").removePrefix("ال") == sounded ||
                            token.removePrefix("ف").removePrefix("ال") == sounded
                    }
                }
            }
    }

    /** Words for comparison only: no case, diacritics or hamza shapes. */
    private fun normaliseToken(token: String): String = token.lowercase().trim('\'')
        .filter { it !in 'ً'..'ْ' && it != 'ٰ' }
        .map { ch ->
            when (ch) {
                'أ', 'إ', 'آ' -> 'ا'
                'ى' -> 'ي'
                'ة' -> 'ه'
                else -> ch
            }
        }.joinToString("")

    private fun clauseTokens(text: String): List<String> =
        Regex("[\\p{L}\\p{M}\\p{N}']+").findAll(text)
            .map { normaliseToken(it.value) }
            .filter { it.isNotEmpty() }.toList()

    /**
     * The candidate's words in order inside the earlier text, within a
     * window only two tokens wider than the candidate: the pronoun or glue
     * word a fragment lost, not a short sentence whose common words happen
     * to occur somewhere in a long one ("He is here." after a paragraph
     * that contains he, is and here far apart).
     */
    private fun isSubsequence(candidate: List<String>, earlier: List<String>): Boolean {
        for (start in earlier.indices) {
            if (earlier[start] != candidate.first()) continue
            var index = 0
            var end = start
            while (end < earlier.size && index < candidate.size) {
                if (earlier[end] == candidate[index]) index++
                end++
            }
            if (index == candidate.size && end - start <= candidate.size + 2) return true
        }
        return false
    }

    /**
     * Whether [candidate] only says again what [earlier] already said: an
     * exact repeat, a fragment whose words run in order inside the earlier
     * text ("حصلت من بونتا" inside "الدليل الذي حصلت عليه من بونتا" --
     * the pronoun عليه is exactly why exact containment never saw it), or
     * a near-repeat sharing at least four content words and the same
     * ending. A sentence carrying a new content word is none of these, so
     * "...from the king. ...from the queen." and "أنا ملك الشياطين. أنت
     * ملك الشياطين." stay whole.
     */
    private fun isDuplicateOf(
        candidate: List<String>,
        earlier: List<String>,
        exactFloor: Int = 4,
    ): Boolean {
        if (candidate.size < 3 || earlier.size < 3) return false
        val content = candidate.filter { it.length >= 3 }.toSet()
        if (content.size < 2) return false
        if (candidate == earlier) return candidate.size >= exactFloor
        if (candidate.size < earlier.size && isSubsequence(candidate, earlier)) {
            return true
        }
        val earlierContent = earlier.filter { it.length >= 3 }.toSet()
        if (content.size >= 3 && content.all { it in earlierContent } &&
            candidate.last() == earlier.last()
        ) {
            return true
        }
        val shared = content.count { it in earlierContent }
        return shared >= 4 && shared * 3 >= content.size * 2 &&
            candidate.last() == earlier.last()
    }

    /** A tail hanging off one of these is style ("and faster"), not a seam. */
    private val CONNECTORS = setOf(
        "and", "but", "or", "then", "so", "while", "when", "because",
        "و", "ثم", "لكن", "او", "بل", "ف",
    )

    /**
     * One sentence whose last lines were read twice, with no period between
     * the reads. The tail must be at most as long as what it repeats and
     * must not hang off a connector, so "busier and busier", "faster and
     * faster and faster" and "أكثر انشغالا وأكثر انشغالا" stay whole.
     */
    private fun dropRepeatedTail(sentence: String): String {
        val matches = Regex("[\\p{L}\\p{M}\\p{N}']+").findAll(sentence).toList()
        val tokens = matches.map { normaliseToken(it.value) }
        if (tokens.size < 6) return sentence
        for (start in 3..tokens.size - 3) {
            val suffix = tokens.subList(start, tokens.size)
            if (suffix.size > start) continue
            if (tokens[start - 1] in CONNECTORS || suffix.first() in CONNECTORS) continue
            if (!isDuplicateOf(suffix, tokens.subList(0, start), exactFloor = 3)) continue
            val head = sentence.substring(0, matches[start].range.first)
                .trim().trimEnd(',', '،', ';', ':').trim()
            val terminator = sentence.trim().lastOrNull()
                ?.takeIf { it == '.' || it == '…' }
            return if (terminator != null && head.lastOrNull() != terminator) {
                head + terminator
            } else {
                head
            }
        }
        return sentence
    }

    /**
     * Drops a clause that only repeats an earlier one -- a tile seam read
     * twice, garble stripping's leftovers, an engine echo. Exclamatory and
     * question sentences are never touched: "أسرع، أسرع!!!", "سأقتلك!
     * سأقتلك!" and an echoed "من بونتا؟" are the author repeating himself,
     * and repeats of two tokens or fewer stay for the same reason.
     */
    private fun dedupeClauses(text: String): String {
        val sentences = text.split(Regex("""(?<=[.!؟…])\s+""")).filter { it.isNotBlank() }
        if (sentences.isEmpty()) return text
        val kept = ArrayList<String>()
        for (raw in sentences) {
            val emphatic = raw.trim().lastOrNull()?.let { it in "!?؟" } == true
            val sentence = if (emphatic) raw else dropRepeatedTail(raw)
            val tokens = clauseTokens(sentence)
            val duplicate = !emphatic && kept.any { isDuplicateOf(tokens, clauseTokens(it)) }
            if (!duplicate) kept.add(sentence)
        }
        return kept.joinToString(" ")
    }

    /** Whether an answer still carries a clause twice: worth a second look. */
    fun hasDuplicateClause(text: String): Boolean =
        clauseTokens(dedupeClauses(text)) != clauseTokens(text)

    /**
     * The seam tail as its own block: one tile read the bubble whole, the
     * next read only its last lines, and containment at 55% never called a
     * one-line tail a duplicate -- so the renderer merged the overlapping
     * boxes and appended the fragment. Text level only: a block goes when
     * at least half of the smaller box overlaps a longer block and its
     * words only repeat that block. A neighbouring bubble, however near,
     * carries new words and stays.
     */
    fun dropDuplicateBlocks(blocks: List<TranslateBlock>): List<TranslateBlock> {
        if (blocks.size <= 1) return blocks
        val order = blocks.sortedWith(
            compareByDescending<TranslateBlock> { clauseTokens(it.original).size }
                .thenByDescending { it.width * it.height },
        )
        val kept = ArrayList<TranslateBlock>(blocks.size)
        for (block in order) {
            val tokens = clauseTokens(block.original)
            val duplicate = kept.any { other ->
                overlapShare(block, other) >= 0.5f &&
                    isDuplicateOf(tokens, clauseTokens(other.original), exactFloor = 3)
            }
            if (!duplicate) kept.add(block)
        }
        return kept.sortedWith(compareBy({ it.top }, { it.left }))
    }

    /** Intersection as a share of the smaller box. */
    private fun overlapShare(a: TranslateBlock, b: TranslateBlock): Float {
        val width = minOf(a.right, b.right) - maxOf(a.left, b.left)
        val height = minOf(a.bottom, b.bottom) - maxOf(a.top, b.top)
        if (width <= 0f || height <= 0f) return 0f
        val smaller = minOf(a.width * a.height, b.width * b.height)
        return if (smaller > 0f) width * height / smaller else 0f
    }
'''
rep(CLEANUP, OLD_DEDUPE, NEW_DEDUPE)

# ------------------------------------------------------------ engine hooks
rep(ENGINE, '''        val unique = dedupe(blocks).map { block ->
            block.copy(original = TranslateTextCleanup.cleanSource(block.original))
        }.filter { it.original.isNotBlank() }
''', '''        // The seam tail dedupe() cannot call a duplicate (a one-line tail
        // is nowhere near 55% of the bubble) goes here, on its words.
        val unique = TranslateTextCleanup.dropDuplicateBlocks(
            dedupe(blocks).map { block ->
                block.copy(original = TranslateTextCleanup.cleanSource(block.original))
            }.filter { it.original.isNotBlank() },
        )
''')
rep(ENGINE, '''        if (TranslateTextCleanup.hasGarbledLatin(answer)) return true
        if (TranslateTextCleanup.hasSemanticError(text, answer)) return true
''', '''        if (TranslateTextCleanup.hasGarbledLatin(answer)) return true
        if (TranslateTextCleanup.hasSemanticError(text, answer)) return true
        if (TranslateTextCleanup.hasDuplicateClause(answer)) return true
''')
rep(ENGINE, '''                    (if (TranslateTextCleanup.hasSemanticError(text, answer)) 2 else 0) +
''', '''                    (if (TranslateTextCleanup.hasSemanticError(text, answer)) 2 else 0) +
                    (if (TranslateTextCleanup.hasDuplicateClause(answer)) 2 else 0) +
''')

# ------------------------------------- gtx segments in order, never keyed
rep(GOOGLE, '''            val byOriginal = LinkedHashMap<String, String>()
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
''', '''            val byOriginal = LinkedHashMap<String, String>()
            val pieces = ArrayList<String>()
            for (i in 0 until segments.length()) {
                val segment = segments.optJSONArray(i) ?: continue
                val piece = segment.opt(0) as? String ?: continue
                pieces.add(piece)
                val original = (segment.opt(1) as? String)?.trim().orEmpty()
                byOriginal[original] = (byOriginal[original] ?: "") + piece
            }
            if (texts.size == 1) {
                // One text comes back split into its sentences: join them in
                // order. Keying them by original text concatenated a sentence
                // that occurs twice under its first key -- doubled in one
                // bubble of the numbered block, missing from the other.
                val joined = pieces.joinToString("").trim()
                return if (joined.isEmpty()) emptyMap() else mapOf(texts[0] to joined)
            }
''')

# Reader AI-only pages never reach translateBlocks, so the seam tail
# goes at the shared door too.
rep(RUNNER, "                val blocks = engine.dedupe(rawBlocks)\n",
    "                val blocks = TranslateTextCleanup.dropDuplicateBlocks(engine.dedupe(rawBlocks))\n")

# ------------------------------------------------------- r62 actually runs
rep(CACHE, '''        const val TRANSLATION_VERSION = 4
''', '''        // r63: loose/pinned pages from older layers retranslate once, so a
        // translation fix is visible on pages prefetch already touched.
        // Archived CBZ chapters keep their text until translated again.
        const val TRANSLATION_VERSION = 5
''')

rep(MEMORY, '''    const val THRESHOLD = 4
''', '''    // r63: 4 never saw a fluent-but-wrong bubble. A dropped number or a
    // tripled word alone is worth the one capped review; clean bubbles
    // still score 0-2 and cost nothing.
    const val THRESHOLD = 3
''')
rep(MEMORY, '''        // Sounded-out common words (وونت/جوينج) and the known inversions.
        if (TranslateTextCleanup.hasSemanticError(src, out)) points += 5
''', '''        // Sounded-out common words (وونت/جوينج/بوسيير) and the known
        // inversions, and a clause the answer carries twice.
        if (TranslateTextCleanup.hasSemanticError(src, out)) points += 5
        if (TranslateTextCleanup.hasDuplicateClause(out)) points += 5
''')

# Chapter context seeded from pages already on disk: a previous page a
# prefetch or an earlier partial run stored used to contribute nothing.
rep(RUNNER, '''            deferReview = true,
            allowAiReview = true,
        )
''', '''            deferReview = true,
            allowAiReview = true,
        )
        // Pages already stored still speak: seed the scene context from the
        // two pages before each missing one, or a chapter resumed after a
        // prefetch or a partial run starts every page with no previous page.
        val missingIds = missing.map { it.id }.toSet()
        pages.forEachIndexed { index, page ->
            if (page.id in missingIds) {
                for (back in 1..2) {
                    val earlier = pages.getOrNull(index - back) ?: break
                    if (earlier.id in missingIds) continue
                    val stored = chapterStore
                        .read(chapterStore.key(earlier.id, overlayFlag, FAST_TAG))
                        ?.first ?: continue
                    chapterSession.notePage(
                        earlier.id,
                        stored.sortedWith(compareBy({ it.top }, { it.left }))
                            .map { it.original },
                    )
                }
            }
        }
''')

# OCR crop retries: trigger where the errors are, acceptance still strict
# (comparable length, no quality drop, same caps and budgets).
rep(OCR, 'val small = line.box.bottom - line.box.top <= 26 &&',
    'val small = line.box.bottom - line.box.top <= 30 &&')
rep(OCR, 'if (quality >= 0.75 && !lowConfidence && !small) return null',
    # One unknown name in a 3-word line is exactly 0.75: at 0.75 the
    # doubtful lines Ahmed actually gets never paid for a crop.
    'if (quality >= 0.85 && !lowConfidence && !small) return null')
rep(OCR, '''                (after >= before + 0.15 || (after >= before && confidenceGain >= 0.08f))''',
    '''                (after >= before + 0.10 || (after >= before && confidenceGain >= 0.05f))''')
rep(OCR, '''        return (after >= 0.5 && after >= before + 0.10) ||
            (before >= 0.5 && after >= before && confidenceGain >= 0.08f)''',
    '''        return (after >= 0.5 && after >= before + 0.08) ||
            (before >= 0.5 && after >= before && confidenceGain >= 0.05f)''')

# -------------------------------------- post-conditions, both sides
cleanup = read(CLEANUP)
for fragment in (
        # new behaviour
        'fun hasDuplicateClause(text: String): Boolean',
        'fun dropDuplicateBlocks(blocks: List<TranslateBlock>): List<TranslateBlock>',
        'hasSoundedOutCommonWord(lower, answer)',
        'listOf("iest", "ier", "ily", "iness", "ied", "ies")',
        'heebie[-\\\\s]+jeebies',
        'exactFloor: Int = 4',
        # confirmed behaviour that must survive
        '"franken" to "فرانكن"',
        '"zahara" to "زاهارا"',
        'fun protectNamesDetailed(',
        'private fun hasEnglishMorphology(lower: String): Boolean',
        'fun guardOutput(source: String, translated: String): String',
        'out = normaliseMsa(out)',
        'fun quality(text: String): Double',
        'fun isStale(blocks: List<TranslateBlock>): Boolean',
        '"psht" to "بشت"',
):
    assert fragment in cleanup, 'r63 post-condition missing: ' + fragment
assert 'counts[lower] = (counts[lower] ?: 0) + 1' in cleanup
engine = read(ENGINE)
for fragment in ('dropDuplicateBlocks(', 'hasDuplicateClause(answer)',
                 'private fun parseNumbered(answer: String, count: Int): List<String>?',
                 'fun groupBubbles(blocks: List<TranslateBlock>): List<TranslateBlock>',
                 'session?.previousBubbles(pageId)'):
    assert fragment in engine, 'r63 engine post-condition missing: ' + fragment
assert 'pieces.joinToString("")' in read(GOOGLE)
assert 'TRANSLATION_VERSION = 5' in read(CACHE)
assert 'const val THRESHOLD = 3' in read(MEMORY)
assert 'allowAiReview = true' in read(RUNNER) and 'notePage(' in read(RUNNER)
ocr = read(OCR)
assert 'quality >= 0.85' in ocr and 'MAX_CROP_RETRIES = 12' in ocr
# Grouping geometry is r63_grouping_render.py (runs first; sameParagraph replaced there).

print('r63 part B: duplicated tails dropped at source/block/output level, '
      'comparative morphology never name-protected, sounded-out check, '
      'translation version 5, review threshold 3, context seeded, '
      'OCR crop trigger loosened')
