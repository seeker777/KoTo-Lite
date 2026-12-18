#!/usr/bin/env python3
"""KoTo Lite r49: names, SFX and stray fragments in normal speech bubbles.

Ahmed's r47 example (white bubbles, black lettering):
  "ZAHARA. SO THAT'S HER REAL NAME... PSHT. NICE, YOU'VE GOT YOURSELF A
   CONSISTENT ONE. I MARVEL AT THE FACT SHE SUBMITTED TO YOU. THAT'S
   IMPRESSIVE."
came out with the name changed (ZAHARA -> زهراء), "real name" as اسمها
المقروء, "Psht" left in Latin, a "wpressve" fragment (from IMPRESSIVE)
inside the Arabic and a duplicated garbled clause. The next bubble gained
stray fragments (آيس / ر / سمعت الجليد) that are not in the original.

r48 already strips "wpressve" (consonant run) and would strip "Psht" too,
losing the sound effect. The rest remained. r49, still no extra AI calls:
- SFX are transliterated (psht -> بشت, hmph -> همف, ...) instead of being
  left in Latin or stripped, and never trigger an OCR retry.
- A leading lone name ("Zahara. ...") is preserved: the output's opening
  lone-word sentence is replaced with a transliteration of the actual name
  (زاهارا), so the free translator cannot substitute a different Arabic
  name (زهراء).
- Source-aware phrase corrections: real/true name -> الاسم الحقيقي,
  consistent -> ثابت, submitted to you -> خضعت لك, marvel -> يعجبني.
- Stray Arabic fragments are cleaned: lone single letters, آيس/الجليد when
  the source has no ice, and duplicated clauses left by garble stripping.
- The dictionary gains ordinary dialogue words (impressive, consistent,
  submitted, marvel, barely, contain, conceal, struggling...) so normal
  bubbles stop looking like garble to the OCR-retry/quality checks, and
  recurring misreads (wpressve -> impressive) are repaired pre-translation.
- Cache: AI tag ai4 -> ai5; loose pages stored with SFX Latin, stray
  fragments or a substituted leading name are stale and retranslate.
  Archived CBZ chapters keep their old text until re-translated.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
CLEANUP = MT + 'TranslateTextCleanup.kt'
RUNNER = MT + 'TranslateRunner.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r49: ' + message)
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


# --- OCR retry: sound effects are not garble ---------------------------------
rep(
    CLEANUP,
    """                val token = match.value.lowercase().trim('\\'')
                token.length >= 3 && token !in WORDS && (""",
    """                val token = match.value.lowercase().trim('\\'')
                token.length >= 3 && token !in WORDS && token !in SFX && (""",
)

# --- staleness: SFX Latin, stray fragments, substituted leading name --------
rep(
    CLEANUP,
    """    fun isStale(blocks: List<TranslateBlock>): Boolean = blocks.any { block ->
        hasGarbledLatin(block.translated) ||
            isTransliteratedCommonWord(block.original, block.translated) ||
            (block.original.count { it.isLetter() } >= 12 && quality(block.original) < 0.35)
    }""",
    """    fun isStale(blocks: List<TranslateBlock>): Boolean = blocks.any { block ->
        hasGarbledLatin(block.translated) ||
            LATIN_TOKEN.findAll(block.translated).any { it.value.lowercase() in SFX } ||
            hasStrayFragments(block.original, block.translated) ||
            leadingNameMismatch(block.original, block.translated) ||
            isTransliteratedCommonWord(block.original, block.translated) ||
            (block.original.count { it.isLetter() } >= 12 && quality(block.original) < 0.35)
    }

    /** Arabic fragments with no source: lone letters, آيس/الجليد without ice. */
    private fun hasStrayFragments(source: String, translated: String): Boolean {
        if (Regex(\"\"\"(^|\\s)[\\u0627-\\u064A](?=\\s|[.،؟!]|$)\"\"\").containsMatchIn(translated)) {
            return true
        }
        val words = LATIN_TOKEN.findAll(source).map { it.value.lowercase() }.toSet()
        return "ice" !in words && "snow" !in words &&
            ("آيس" in translated || "الجليد" in translated)
    }

    /** "Zahara. ..." stored opening with a different name (زهراء). */
    private fun leadingNameMismatch(source: String, translated: String): Boolean {
        val name = leadingName(source) ?: return false
        val expected = transliterateName(name)
        if (expected in translated) return false
        return Regex(\"\"\"^([\\u0600-\\u06FF]+)[.!…]\"\"\").containsMatchIn(translated.trim())
    }

    /**
     * A lone capitalised unknown word opening the block ("Zahara. So that's
     * her real name...") is a name being addressed/introduced, not dialogue.
     */
    private fun leadingName(source: String): String? {
        val match = Regex(\"\"\"^([A-Z][a-z]{2,})[.!…]\\s\"\"\").find(source.trim()) ?: return null
        val name = match.groupValues[1]
        val lower = name.lowercase()
        return name.takeIf { lower !in WORDS && lower !in GLOSSARY && lower !in SFX }
    }

    /** Rough English-name transliteration: Zahara -> زاهارا, Naruto -> ناروتو. */
    private fun transliterateName(name: String): String {
        val lower = name.lowercase()
        val out = StringBuilder()
        var i = 0
        while (i < lower.length) {
            val pair = lower.substring(i, minOf(i + 2, lower.length))
            val digraph = when (pair) {
                "sh" -> "ش"; "ch" -> "تش"; "kh" -> "خ"; "th" -> "ث"
                "dh" -> "ذ"; "gh" -> "غ"; "ph" -> "ف"; "ck" -> "ك"
                "oo" -> "و"; "ee" -> "ي"; "ea" -> "ي"; "ou" -> "و"
                else -> null
            }
            if (digraph != null) {
                out.append(digraph)
                i += 2
                continue
            }
            val ch = lower[i]
            // Silent final e ("Luke" -> لوك), doubled consonants collapse.
            if (ch == 'e' && i == lower.length - 1 && i > 0) break
            if (i > 0 && ch == lower[i - 1] && ch !in "aeiou") {
                i++
                continue
            }
            out.append(
                when (ch) {
                    'a' -> if (i == 0) "أ" else "ا"
                    'e' -> if (i == 0) "إ" else "ي"
                    'i' -> if (i == 0) "إ" else "ي"
                    'o', 'u' -> "و"
                    'y' -> "ي"
                    'b' -> "ب"; 'c', 'k', 'q' -> "ك"; 'd' -> "د"; 'f' -> "ف"
                    'g', 'j' -> "ج"; 'h' -> "ه"; 'l' -> "ل"; 'm' -> "م"
                    'n' -> "ن"; 'p' -> "ب"; 'r' -> "ر"; 's' -> "س"
                    't' -> "ت"; 'v' -> "ف"; 'w' -> "و"; 'x' -> "كس"
                    'z' -> "ز"
                    else -> ""
                },
            )
            i++
        }
        return out.toString()
    }""",
)

# --- guardOutput: name preservation, phrase corrections, SFX, fragments ----
rep(
    CLEANUP,
    """        val lowerSource = source.lowercase()
        if ("feast" in lowerSource) {""",
    """        val lowerSource = source.lowercase()
        // A leading lone name keeps its own transliteration: the free
        // translator must not substitute a different Arabic name for it.
        leadingName(source)?.let { name ->
            val expected = transliterateName(name)
            if (expected !in out) {
                out = Regex(\"\"\"^([\\u0600-\\u06FF]+)([.!…])\"\"\")
                    .replace(out) { m -> expected + m.groupValues[2] }
            }
        }
        if ("real name" in lowerSource || "true name" in lowerSource) {
            out = out.replace("اسمها المقروء", "اسمها الحقيقي")
                .replace("اسمه المقروء", "اسمه الحقيقي")
                .replace("الاسم المقروء", "الاسم الحقيقي")
                .replace("اسمها المقروءة", "اسمها الحقيقي")
        }
        if ("consistent" in lowerSource) {
            out = out.replace("واحدة متسقة", "واحدة ثابتة")
                .replace("شخص متسق", "شخص ثابت")
        }
        if ("submitted" in lowerSource) {
            out = out.replace("قدمته لك", "خضعت لك")
                .replace("قدمت نفسها لك", "خضعت لك")
                .replace("قدم نفسه لك", "خضع لك")
        }
        if ("marvel" in lowerSource) {
            out = out.replace("أتعجب من الوجه الذي", "يعجبني أنها")
                .replace("أتعجب من الوجه", "يعجبني")
                .replace("أتعجب من حقيقة أن", "يعجبني أن")
                .replace("أتعجب من الجزء الذي", "يعجبني أنها")
            // Garble-remnant duplicate of the marvel clause.
            out = out.replace(Regex(\"\"\"هذا تعجب من الجزء الذي [^.]*\\.\"\"\"), "")
        }
        if ("feast" in lowerSource) {""",
)

rep(
    CLEANUP,
    """                when {
                    lower in KEEP_LATIN -> token
                    lower in GLOSSARY -> GLOSSARY.getValue(lower)""",
    """                when {
                    lower in KEEP_LATIN -> token
                    lower in SFX -> SFX.getValue(lower)
                    lower in GLOSSARY -> GLOSSARY.getValue(lower)""",
)

rep(
    CLEANUP,
    """        out = out.replace(Regex(\"\"\"\\s+\"\"\"), " ")
            .replace(Regex(\"\"\"(^|\\s)(في|من|إلى|على|عن)\\s+\\2(?=\\s|$)\"\"\"), "$1$2")""",
    """        // Stray fragments with no source: آيس/الجليد without ice, lone
        // letters, and clauses duplicated by garble stripping.
        if ("ice" !in sourceWords && "snow" !in sourceWords) {
            out = out.replace(Regex(\"\"\"\\s*سمعت الجليد\\.?\"\"\"), "")
                .replace("آيس ", "").replace(" آيس", "")
                .replace("الجليد ", "").replace(" الجليد", "")
        }
        out = out.replace(Regex(\"\"\"(^|\\s)[\\u0627-\\u064A](?=\\s|[.،؟!])\"\"\"), "$1")
        out = dedupeClauses(out)
        out = out.replace(Regex(\"\"\"\\s+\"\"\"), " ")
            .replace(Regex(\"\"\"(^|\\s)(في|من|إلى|على|عن)\\s+\\2(?=\\s|$)\"\"\"), "$1$2")""",
)

# --- dedupeClauses + SFX table, next to the garble map -----------------------
rep(
    CLEANUP,
    """    /** Recurring display-lettering misreads, repaired before translation. */""",
    """    /**
     * Drops a sentence that mostly repeats an earlier one — what garble
     * stripping leaves behind ("...قدمته لك. هذا تعجب من الجزء الذي قدمته لك.").
     */
    private fun dedupeClauses(text: String): String {
        val sentences = text.split(Regex(\"\"\"(?<=[.!؟…])\\s+\"\"\")).filter { it.isNotBlank() }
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

    /** Sound effects: transliterated, never left in Latin or stripped. */
    private val SFX: Map<String, String> = mapOf(
        "psht" to "بشت", "tsh" to "تش", "hmph" to "همف", "hmm" to "همم",
        "sigh" to "تنهيدة", "gasp" to "شهقة", "gulp" to "بلع", "thud" to "دوي",
        "boom" to "بوم", "bang" to "بانج", "crash" to "تحطم", "whoosh" to "هفيف",
        "rustle" to "حفيف", "crack" to "طقطقة", "snap" to "فرقعة",
        "drip" to "تنقيط", "splash" to "رشقة", "roar" to "زئير",
        "growl" to "هدير", "pant" to "لهاث", "cough" to "سعال",
        "haha" to "هاها", "heh" to "هيه", "tch" to "تش", "argh" to "آرغ",
        "ugh" to "أوف", "huh" to "ها؟", "wow" to "واو", "hey" to "هيه",
        "shh" to "ششش", "tsk" to "تسك", "grr" to "غرر", "sob" to "نشيج",
        "sniff" to "شهيق", "yawn" to "تثاؤب", "chuckle" to "ضحكة",
        "giggle" to "قهقهة", "scream" to "صرخة", "shout" to "صيحة",
    )

    /** Recurring display-lettering misreads, repaired before translation. */""",
)

rep(
    CLEANUP,
    """        "thedemon" to "the demon", "kng" to "king",""",
    """        "thedemon" to "the demon", "kng" to "king",
        "wpressve" to "impressive", "impressve" to "impressive",
        "impresive" to "impressive",""",
)

# --- dictionary: ordinary dialogue words are not garble ----------------------
rep(
    CLEANUP,
    """            "revolution invasion conquest destruction ruin ruins ashes grave tomb corpse ghost " +""",
    """            "revolution invasion conquest destruction ruin ruins ashes grave tomb corpse ghost " +
            "real impressive consistent submitted submit marvel barely contain conceal struggling " +
            "struggle chi nice yourself fact heard realise realize understand remember forget " +
            "believe suppose expect imagine wonder notice recognise recognize admit deny refuse " +
            "agree disagree promise swear beg plead warn threaten dare challenge invite welcome " +
            "farewell greeting goodbye hello thanks please sorry excuse pardon forgive bless curse " +""",
)

# --- cache: AI pages retranslate once under the new guardrail ----------------
rep(
    RUNNER,
    """    // ai4: r48 guards the AI answer itself and detects garble in any case, so a
    // cached AI page retranslates once on revisit instead of keeping fragments
    // or transliterations forever. Fast/pinned/CBZ keys stay (chapter packing
    // keys on the fast tag); garbled loose fast pages are caught in hydrate.
    private fun aiTag(config: AiConfig): String = "ai4:${config.provider.name.lowercase()}:${config.model}\"""",
    """    // ai5: r49 preserves leading names, transliterates SFX and cleans stray
    // fragments, so a cached AI page retranslates once on revisit. Fast/
    // pinned/CBZ keys stay (chapter packing keys on the fast tag); garbled
    // loose fast pages are caught in hydrate via isStale.
    private fun aiTag(config: AiConfig): String = "ai5:${config.provider.name.lowercase()}:${config.model}\"""",
)

rep(GRADLE, "versionCode = 1334", "versionCode = 1335")

need(CLEANUP, '"psht" to "بشت"')
need(CLEANUP, 'transliterateName')
need(CLEANUP, 'اسمها الحقيقي')
need(RUNNER, '"ai5:')
absent(RUNNER, '"ai4:')
print('r49: names, SFX and stray fragments handled')
