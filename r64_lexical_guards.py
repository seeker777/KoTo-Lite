#!/usr/bin/env python3
"""KoTo Lite r64 part B (lexical guards only, TranslateTextCleanup.kt):
prefixed words inverted by splitting, lone interjections read as
abbreviations, and the one-word tile-seam tail.

The three screenshot bugs, audited against the r63 tree rather than
assumed -- two details of the first diagnosis do not hold, and the
fixes are shaped by what actually happens:

- INHUMANS -> البشر. "inhumans" itself can NOT split today: splitMerged
  only segments into WORDS (the small ~2,000-word dictionary) and
  "humans" is not in it. The singular is the live bug -- "inhuman"
  segments cleanly into in+human, so the translator is handed
  "in human" and the negation is gone -- while "inhumans" is worse in
  a different way: unknown to every list, pronounceable, no English
  morphology, so it is a NAME candidate, and one capital or vocative
  gets it placeholder-protected and sounded out. Same class, verified
  in the tree: underworld (under+world), superhuman, overtake,
  undermine, underdog, overthrow all split; reborn, nonhuman,
  unbound, unholy, distrust, misfortune, demihuman are name
  candidates; invisible/impossible/overcome are already in
  COMMON_WORDS and immortal/undead/hunter/guild already in the
  glossary, so those were never at risk. Note also that of the
  prefixes, only in/over/under/super are in WORDS at all -- un/dis/
  non/re/pre/anti/im/ir/mis can never be a first segment today. They
  are guarded anyway: the guard should not silently stop working the
  day somebody grows the dictionary.

- HM- -> جلالة. sentenceCase returned anything under four letters
  untouched, so HM went out uppercase and the free engine read an
  abbreviation (His Majesty). The SFX table had hmm, not hm, and no
  lone-bubble table existed at all: a bubble that is only a sound was
  whatever the engine guessed.

- "emotionally drained" + a stray استنزفت. A tile seam whose tail is
  ONE word ("...emotionally drained. Drained.") is invisible to r63:
  isDuplicateOf rejects under three tokens and dropRepeatedTail
  starts at six. The Arabic side cannot be the main fix -- the stray
  استنزفت is not even the same token as the مستنزف before it, and
  Arabic word order puts عاطفيا last -- so the rule runs in
  dedupeClauses, which cleanSource already applies to the English
  before anything is sent, with the output pass as a belt.

What part B does:

1. Prefix guard in splitMerged, narrow on purpose. A TWO-part
   segmentation whose first piece is a prefix (in/un/dis/non/over/
   under/re/pre/anti/super/im/ir/mis) and whose second piece is a
   content word is a real prefixed word, not a merge: it goes to the
   translator whole. Two doors stay open, because display lettering
   really does merge words:
   - second piece is a function word (the/this/it/here/there/...):
     inhere, inthere, overthere, underit still split -- no English
     word is prefix+determiner, and those are the words that can
     actually follow a preposition. Auxiliaries are deliberately NOT
     in that list: "in will" never occurs, and overdo is a verb.
   - three or more pieces: a token covering three dictionary words
     is merged lettering (inthedemon, inhumanking, underworldking),
     not a word missing from a 10,000-word list.
   "inthe"/"onthe"/"tothe" never split before either (five letters,
   splitMerged starts at six) -- they and the known preposition
   phrases the guard would otherwise keep whole (indanger, inlove,
   introuble, inbattle, underattack...) are exact entries in the
   existing OCR_GARBLE map. None of them is an English word.
   thedemon/youare/theyare/thisis/demonking/killhim/withthe are
   untouched: their first piece is not a prefix. No suffix rule:
   -ness/-less/-ship compounds that split (hopeless, lordship) split
   into semantically transparent pieces the engine reads correctly,
   unlike a lost negation; the genre ones are in the glossary below.

2. Genre vocabulary in GLOSSARY (never in WORDS: a word added to the
   split dictionary creates new segmentations -- "humans" there is
   exactly what would make inhumans split). A glossary word is
   common, so it is never name-protected, never split, scores full
   OCR quality, and a lone bubble is answered in فصحى locally.
   Curated manhwa stock only -- inhuman(s)/invincible/reborn/
   overpowered/underworld/antihero, goblin/orc/elf/lich/wraith,
   sorcerer/warlock/paladin/regressor/reincarnation/villainess,
   bloodline/constellation/grimoire/stronghold/outcast... -- and
   ambiguous name-or-creature words get no local gloss (phoenix,
   griffin, rogue and sage are in COMMON_WORDS already, titan is
   still a name candidate): the engine reads them in context better
   than a table entry that would answer every lone Phoenix عنقاء. Two generalisations so the
   next word of the class fixes itself without Ahmed reporting it:
   - inflection stems are checked against GLOSSARY too (they were
     checked only against COMMON_WORDS/WORDS, so goblins/guilds/
     dungeons were unknown next to a known singular);
   - a prefix on a known word is ordinary English (unbound,
     distrust, misfortune, irregular, prehistoric): at least six
     letters, remainder at least three and itself listed, and the
     prefix rule never recurses -- Reinhard is not re+in+hard.
     Accepted cost, tested: Ingrid (in+grid) and Antigone
     (anti+gone) stop being name candidates. That is under-protection,
     not r51's over-protection: unprotected, the engine still renders
     a real name as a name, whereas a protected ordinary word is
     guaranteed sounded out.

3. Lone interjections resolved locally in guardOutput, which is
   authoritative over whatever the engine returned (the bubble still
   rides the numbered block -- one request either way, so this costs
   no speed and touches no transport, which is part A's). One to four
   tokens, every token an interjection, no digits and no non-Latin
   letters, so a word inside a sentence and a Korean bubble are never
   touched. Punctuation is preserved, not normalised away: HM- ->
   همم-, HM...? -> همم...؟, AH!!! -> آه!!!. Elongations collapse
   (HMMM, AAAH, HAHAHA, SHHH), uh-oh and ah-ha are phrases, not two
   sounds. The glosses live in the existing SFX table, so a leftover
   Latin "uh" inside a sentence is repaired by the code that already
   did that for "hmm". Pure onomatopoeia that is not an ordinary verb
   (boom/bang/thud/whoosh) is local too; crash/snap/scream stay with
   the engine, which knows a verb from a sound better than a table.
   The under-four-letters exception in sentenceCase is narrowed
   rather than deleted: a short bubble is sentence-cased only when
   every token is a known word, none is a kept acronym, and there is
   no digit -- HM/OH/DIE/RUN are cased, HP/MP/NPC/STR/AGI/EXP and
   "INT: 50" are left exactly as read.

4. The one-word seam tail, period only. A single content word of
   four-plus letters that is exactly the last word of the sentence
   before it, that sentence at least four tokens and ending in a
   plain period, is dropped. Everything intentional is outside that
   shape and tested: exclamatory and question sentences were already
   never deduped (faster, faster!!! / سأقتلك! سأقتلك! / an echoed
   "Dead?"), a comma repeat is one sentence (أسرع أسرع, no no no,
   die die never reach the rule), an ellipsis is drama, not a seam
   ("drained... Drained." stays), a short sentence keeps its punch
   ("He was dead. Dead."), and a word that is not the previous LAST
   word is new information. No two-word or no-period version: the
   reported class is one word after a period, and every widening
   buys false positives in ordinary dialogue.

Unchanged: whole chapters on the free keyless engine, Gemini kept
for reader pages, فصحى, English/Korean source (every rule here is
Latin-token or token-shape based; Hangul bubbles pass through), no
new dependency, no request added or removed, GoogleTranslateClient
and PageTranslationEngine untouched (part A), versionCode and
manga_build.sh untouched (integration owns those, including any
TRANSLATION_VERSION bump for r64 as a whole).
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
CLEANUP = MT + 'TranslateTextCleanup.kt'


def die(message):
    print('r64B: ' + message)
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


if 'localInterjection' in read(CLEANUP):
    print('r64B: lexical guards already applied, nothing to do')
    sys.exit(0)

# --------------------------------- ordinary English: stems + prefixes
# The signature grows a flag so the prefix rule can ask "is the rest a
# listed word" without stripping a second prefix off a name.
rep(CLEANUP, '''    private fun isCommonWord(lower: String): Boolean {
''', '''    private fun isCommonWord(lower: String, allowPrefix: Boolean = true): Boolean {
''')

rep(CLEANUP, '''        return stems.any { it in COMMON_WORDS || it in WORDS }
    }
''', '''        // The glossary too: goblins/guilds/dungeons were unknown words
        // sitting next to a known singular, because stems were only ever
        // checked against the two frequency lists.
        if (stems.any { it in COMMON_WORDS || it in WORDS || it in GLOSSARY }) {
            return true
        }
        // A prefix on a known word is ordinary English, however rare the
        // whole is: unbound, distrust, misfortune, irregular, unholy,
        // prehistoric. Unknown and pronounceable, they were name
        // candidates, and one capital got them sounded out instead of
        // translated -- the r51 failure in a new shape. Six letters and a
        // listed remainder of three or more, and never a second prefix:
        // Reinhard is not re+in+hard, Immorte is not im+morte. Ingrid
        // (in+grid) does stop being a name candidate; unprotected, the
        // engine still renders a real name as a name, while a protected
        // ordinary word is guaranteed wrong.
        if (!allowPrefix || lower.length < 6) return false
        return WORD_PREFIXES.any { prefix ->
            lower.startsWith(prefix) && lower.length - prefix.length >= 3 &&
                isCommonWord(lower.substring(prefix.length), allowPrefix = false)
        }
    }
''')

# -------------------------------------------- lone interjection, local
rep(CLEANUP, '''        var out = translated.trim()
        if (out.isEmpty()) return out
''', '''        var out = translated.trim()
        // A bubble that is only a sound is answered here, whatever the
        // engine made of it: HM- came back جلالة, an abbreviation read
        // as His Majesty. Local and authoritative, blank answer included.
        localInterjection(source)?.let { return it }
        if (out.isEmpty()) return out
''')

rep(CLEANUP, '''    private fun trailingPunctuation(source: String): String = when (source.trim().lastOrNull()) {
''', '''    /**
     * Sounds a bubble can consist of, glossed in [SFX]. Interjections and
     * the onomatopoeia that is not also an ordinary verb: crash, snap and
     * scream stay with the translator, which knows a verb from a sound
     * better than a table does.
     */
    private val LONE_INTERJECTIONS = setOf(
        "hm", "hmm", "hmph", "mm", "mmm", "um", "uh", "ah", "oh", "eh",
        "huh", "heh", "ha", "hah", "haha", "hehe", "aha", "pfft", "pff",
        "tch", "tsh", "tsk", "whoa", "woah", "wow", "ouch", "ow", "yay",
        "ahem", "phew", "whew", "meh", "eek", "yikes", "oi", "hey",
        "alas", "yeah", "yep", "nope", "nah", "shh", "grr", "argh",
        "ugh", "psht", "boom", "bang", "thud", "whoosh",
    )

    /** One interjection's Arabic, elongations collapsed (HMMM, AAAH, HAHAHA). */
    private fun interjectionGloss(lower: String): String? {
        val key = when {
            lower in LONE_INTERJECTIONS -> lower
            Regex("(ha){2,}").matches(lower) -> "haha"
            Regex("(he){2,}").matches(lower) -> "hehe"
            Regex("hm+").matches(lower) -> "hmm"
            Regex("m{2,}").matches(lower) -> "mmm"
            Regex("a+h+").matches(lower) -> "ah"
            Regex("o+h+").matches(lower) -> "oh"
            Regex("u+h+").matches(lower) -> "uh"
            Regex("sh{2,}").matches(lower) -> "shh"
            Regex("gr{2,}").matches(lower) -> "grr"
            else -> return null
        }
        // "huh" is glossed ها؟ in SFX; the bubble's own punctuation wins.
        return SFX[key]?.trimEnd('؟')
    }

    /**
     * A bubble that is only a sound, in Arabic, or null. One to four
     * tokens and every one of them an interjection, no digits, no letter
     * that is not Latin -- so a word inside a sentence, a stat panel and a
     * Korean bubble are never touched. Punctuation is the author's and is
     * kept exactly: a cut-off HM- stays cut off (همم-), HM...? keeps its
     * ellipsis, AH!!! keeps its three marks.
     */
    private fun localInterjection(source: String): String? {
        val matches = LATIN_TOKEN.findAll(source).toList()
        if (matches.isEmpty() || matches.size > 4) return null
        if (source.any {
                it.isDigit() ||
                    (it.isLetter() && it !in 'a'..'z' && it !in 'A'..'Z')
            }
        ) {
            return null
        }
        val lowers = matches.map { it.value.lowercase().trim('\\'') }
        val glosses = lowers.map { interjectionGloss(it) ?: return null }
        val text = source.trim()
        // Phrases, not two sounds in a row.
        val phrase = when (lowers) {
            listOf("uh", "oh") -> "يا للهول"
            listOf("ah", "ha") -> "آها"
            else -> null
        }
        if (phrase != null) {
            val tail = text.takeLastWhile { it in "!?….-" }.replace('?', '؟')
            return phrase + tail
        }
        var index = 0
        return LATIN_TOKEN.replace(text) { glosses[index++] }
            .replace('?', '؟').replace(',', '،').replace(';', '؛').trim()
    }

    private fun trailingPunctuation(source: String): String = when (source.trim().lastOrNull()) {
''')

# ------------------------------------------------- the one-word seam
rep(CLEANUP, '''            val tokens = clauseTokens(sentence)
            val duplicate = !emphatic && kept.any { isDuplicateOf(tokens, clauseTokens(it)) }
            if (!duplicate) kept.add(sentence)
''', '''            val tokens = clauseTokens(sentence)
            val duplicate = !emphatic && kept.any { isDuplicateOf(tokens, clauseTokens(it)) }
            // The seam tail at its smallest: one word ("...emotionally
            // drained. Drained."), which r63 could not see at any level --
            // isDuplicateOf starts at three tokens. It has to go on the
            // English side, in cleanSource: by the Arabic the stray word
            // is استنزفت next to مستنزف, not even the same token.
            val seamWord = !emphatic && tokens.size == 1 &&
                isSeamWordRepeat(tokens[0], sentence, kept.lastOrNull())
            if (!duplicate && !seamWord) kept.add(sentence)
''')

rep(CLEANUP, '''    /** Whether an answer still carries a clause twice: worth a second look. */
''', '''    /**
     * A single content word that is exactly the last word of the sentence
     * before it: the last line of a bubble, read by two tiles. Period
     * only, and every intentional shape is outside it. A comma repeat is
     * one sentence and never arrives here (أسرع أسرع, no no no, die die),
     * exclamatory and question sentences are not deduped at all
     * ("faster, faster!!!", an echoed "Dead?"), an ellipsis is drama
     * ("drained... Drained." stays), a sentence under four tokens keeps
     * its punch ("He was dead. Dead."), and a word that is not the
     * previous LAST word is new information, however short.
     */
    private fun isSeamWordRepeat(word: String, sentence: String, previous: String?): Boolean {
        if (previous == null || word.length < 4) return false
        if (word in CONNECTORS || word in FUNCTION_WORDS) return false
        val current = sentence.trim()
        val earlier = previous.trim()
        if (!earlier.endsWith(".") || earlier.endsWith("...")) return false
        if (current.endsWith("...") || current.endsWith("…")) return false
        if (!current.endsWith(".") && current.lastOrNull()?.isLetter() != true) return false
        val earlierTokens = clauseTokens(earlier)
        return earlierTokens.size >= 4 && earlierTokens.last() == word
    }

    /** Whether an answer still carries a clause twice: worth a second look. */
''')

# ---------------------------------------------- SFX: the missing sounds
rep(CLEANUP, '''        "giggle" to "قهقهة", "scream" to "صرخة", "shout" to "صيحة",
    )
''', '''        "giggle" to "قهقهة", "scream" to "صرخة", "shout" to "صيحة",
        // Interjections. hm was missing next to hmm, which is the whole
        // reason a lone HM- could be read as an abbreviation. In SFX, not
        // only in the lone-bubble table, so a leftover Latin "uh" inside a
        // sentence is repaired by the code that already repaired "hmm".
        "hm" to "همم", "mm" to "ممم", "mmm" to "ممم", "um" to "إمم",
        "uh" to "أه", "ah" to "آه", "oh" to "أوه", "eh" to "إه",
        "ha" to "ها", "hah" to "هاه", "hehe" to "هيهي", "aha" to "آها",
        "pfft" to "بفت", "pff" to "بف", "whoa" to "واو", "woah" to "واو",
        "ouch" to "آخ", "ow" to "آخ", "yay" to "مرحى", "ahem" to "أحم",
        "phew" to "أوف", "whew" to "أوف", "meh" to "مه", "eek" to "إييك",
        "yikes" to "يا للهول", "oi" to "هيه", "alas" to "واحسرتاه",
        "yeah" to "أجل", "yep" to "أجل", "nope" to "كلا", "nah" to "كلا",
    )
''')

# ------------------------------ merged lettering the prefix guard keeps
rep(CLEANUP, '''        "impresive" to "impressive",
    )
''', '''        "impresive" to "impressive",
        // Merged lettering no segmentation rule may guess at. inthe and
        // onthe are five letters, under splitMerged's floor, so they never
        // split; indanger and inlove are the preposition phrases the
        // prefix guard in splitMerged now keeps whole, because in+human
        // and in+danger are the same shape and only one of them is a word.
        // Exact tokens, and not one of them is English.
        "inthe" to "in the", "onthe" to "on the", "tothe" to "to the",
        "ofthe" to "of the", "atthe" to "at the", "forthe" to "for the",
        "bythe" to "by the", "sheis" to "she is", "itis" to "it is",
        "weare" to "we are", "indanger" to "in danger",
        "inlove" to "in love", "introuble" to "in trouble",
        "inbattle" to "in battle", "inpain" to "in pain",
        "inshock" to "in shock", "inhell" to "in hell",
        "intown" to "in town", "infact" to "in fact",
        "intime" to "in time", "infront" to "in front",
        "incharge" to "in charge", "incontrol" to "in control",
        "insecret" to "in secret", "inpeace" to "in peace",
        "invain" to "in vain", "underattack" to "under attack",
        "underfire" to "under fire", "overthetop" to "over the top",
    )
''')

# --------------------------------------------------- genre vocabulary
rep(CLEANUP, '''        "demise" to "هلاك", "sigh" to "تنهيدة", "move" to "تحرك",
    )
''', '''        "demise" to "هلاك", "sigh" to "تنهيدة", "move" to "تحرك",
        // Genre stock the frequency lists do not carry (r64). Here, never
        // in WORDS: a word in the split dictionary creates segmentations,
        // and "humans" there is exactly what would make inhumans split.
        // A glossary word is common -- never name-protected, never split,
        // full OCR quality -- and a lone bubble is answered locally, which
        // is what these glosses are for; in a sentence the translator
        // still does the grammar. Name-or-creature words (phoenix, titan)
        // get no local gloss: context beats a table there.
        "inhuman" to "غير بشري", "inhumans" to "غير البشر",
        "nonhuman" to "غير بشري", "demihuman" to "نصف بشري",
        "superhuman" to "فوق بشري", "inhumane" to "لا إنساني",
        "invincible" to "لا يُقهر", "invisible" to "غير مرئي",
        "impossible" to "مستحيل", "immortals" to "الخالدون",
        "reborn" to "بُعث من جديد", "overpowered" to "قوي بشكل مفرط",
        "underworld" to "العالم السفلي", "antihero" to "بطل مضاد",
        "unkillable" to "لا يمكن قتله", "unbreakable" to "لا ينكسر",
        "unstoppable" to "لا يمكن إيقافه", "unbeatable" to "لا يُهزم",
        "unmatched" to "لا نظير له", "unrivaled" to "لا منافس له",
        "undying" to "لا يموت", "unholy" to "مدنّس",
        "supernatural" to "خارق للطبيعة", "demonic" to "شيطاني",
        "celestial" to "سماوي", "apocalypse" to "نهاية العالم",
        "calamity" to "كارثة", "otherworldly" to "من عالم آخر",
        "arcane" to "غامض", "eldritch" to "مفزع",
        "goblin" to "غوبلن", "orc" to "أورك", "elf" to "إلف",
        "elves" to "الإلف", "dwarf" to "قزم", "dwarves" to "أقزام",
        "vampire" to "مصاص دماء", "zombie" to "زومبي",
        "werewolf" to "مستذئب", "skeleton" to "هيكل عظمي",
        "lich" to "ليتش", "wraith" to "شبح", "ghoul" to "غول",
        "slime" to "سلايم", "ogre" to "أوغر", "troll" to "ترول",
        "hellhound" to "كلب الجحيم", "deity" to "إله",
        "goddess" to "إلهة", "mutant" to "متحول",
        "sorcerer" to "ساحر", "warlock" to "مشعوذ",
        "paladin" to "فارس مقدس", "summoner" to "مستدعٍ",
        "berserker" to "محارب هائج", "alchemist" to "خيميائي",
        "blacksmith" to "حداد", "mercenary" to "مرتزق",
        "swordsman" to "سيّاف", "spearman" to "رمّاح",
        "cultivator" to "مزارع", "regressor" to "العائد بالزمن",
        "reincarnated" to "متجسد من جديد", "reincarnation" to "التناسخ",
        "villainess" to "الشريرة", "heroine" to "البطلة",
        "protagonist" to "البطل", "antagonist" to "الخصم",
        "necromancy" to "استحضار الأموات", "bandit" to "قاطع طريق",
        "outcast" to "منبوذ", "outlaw" to "خارج عن القانون",
        "heir" to "وريث", "nobility" to "النبلاء",
        "aristocrat" to "أرستقراطي", "commoner" to "عامّي",
        "peasant" to "فلاح", "vassal" to "تابع", "exile" to "نفي",
        "banished" to "منفيّ", "patriarch" to "كبير العشيرة",
        "matriarch" to "كبيرة العشيرة",
        "dungeons" to "زنزانات", "guilds" to "نقابات",
        "hunters" to "صيادون", "constellation" to "كوكبة",
        "incarnation" to "تجسيد", "bloodline" to "سلالة الدم",
        "bloodlust" to "شهوة الدم", "lineage" to "نسب",
        "faction" to "فصيل", "oath" to "قسم", "pact" to "ميثاق",
        "talisman" to "تعويذة", "amulet" to "تميمة", "rune" to "رون",
        "runes" to "رونات", "sigil" to "ختم", "grimoire" to "كتاب تعاويذ",
        "artifact" to "قطعة أثرية", "relic" to "أثر",
        "enchanted" to "مسحور", "cursed" to "ملعون", "hex" to "لعنة",
        "incantation" to "تعويذة", "aura" to "هالة",
        "stamina" to "قدرة التحمل", "agility" to "رشاقة",
        "endurance" to "تحمل", "vitality" to "حيوية",
        "enlightenment" to "التنوير", "fireball" to "كرة نار",
        "fortress" to "قلعة", "citadel" to "قلعة", "stronghold" to "معقل",
        "battlefield" to "ساحة المعركة", "graveyard" to "مقبرة",
        "crypt" to "سرداب", "catacomb" to "سراديب الموتى",
        "shrine" to "مزار", "altar" to "مذبح", "sanctuary" to "ملاذ",
        "garrison" to "حامية", "barracks" to "ثكنات", "siege" to "حصار",
        "plunder" to "نهب", "loot" to "غنائم", "ransom" to "فدية",
        "hostage" to "رهينة", "captive" to "أسير", "rift" to "صدع",
        "omen" to "نذير", "inventory" to "المخزون",
        "cooldown" to "فترة الانتظار", "respawn" to "إعادة الإحياء",
        "underdog" to "الطرف الأضعف", "overthrow" to "إطاحة",
        "distrust" to "انعدام الثقة", "disbelief" to "عدم تصديق",
        "misfortune" to "محنة", "irregular" to "غير منتظم",
    )
''')

# ------------------------------------------------------- prefix guard
rep(CLEANUP, '''    /** "thedemon" -> [the, demon]: full-cover segmentation into dictionary words. */
''', '''    /**
     * Prefixes that carry the meaning. Only in/over/under/super are in
     * WORDS today, so only those can be a first segment; the rest are
     * listed so growing the dictionary cannot quietly reopen the bug,
     * and so [isCommonWord] can recognise unbound and misfortune.
     */
    private val WORD_PREFIXES = listOf(
        "under", "super", "over", "anti", "non", "dis", "mis", "pre",
        "un", "in", "im", "ir", "re",
    )

    /**
     * Words that can actually follow a preposition, and Arabic glue of the
     * same kind. Auxiliaries are not here: "in will" never occurs, and
     * overdo is a verb, not a merge.
     */
    private val FUNCTION_WORDS = setOf(
        "the", "an", "this", "that", "these", "those", "my", "his", "her",
        "our", "their", "your", "its", "it", "him", "them", "us", "me",
        "you", "here", "there", "what", "which", "whose",
        "هذا", "ذلك", "هذه", "تلك", "هنا", "هناك", "الذي", "التي",
        "عليه", "عليها", "منهم", "منها", "فيه", "فيها",
    )

    /** "thedemon" -> [the, demon]: full-cover segmentation into dictionary words. */
''')

rep(CLEANUP, '''        val result = best[word.length] ?: return null
        return result.takeIf { it.size >= 2 }
    }
''', '''        val result = best[word.length] ?: return null
        if (result.size < 2) return null
        // A prefix plus a content word is a word, not a merge. inhuman
        // segmented into in+human and the translator was handed "in human"
        // -- the negation gone, البشر for a race that is not human at all;
        // underworld, superhuman, overtake, undermine and underdog were
        // the same shape. It goes out whole, which the engine reads
        // correctly and a lost prefix never does. Two doors stay open,
        // because display lettering really does merge words: a function
        // word after the prefix (inhere, overthere, underit -- no English
        // word is prefix+determiner), and three pieces or more
        // (inthedemon, inhumanking), which is lettering, not a word
        // missing from a ten-thousand-word list. The preposition phrases
        // this keeps whole, indanger and inlove, are exact OCR_GARBLE
        // entries. No suffix rule: hopeless split into hope+less is read
        // correctly, unlike a lost negation.
        if (result.size == 2 && result[0] in WORD_PREFIXES &&
            result[1] !in FUNCTION_WORDS
        ) {
            return null
        }
        return result
    }
''')

# ------------------------------------------- short bubbles, known only
rep(CLEANUP, '''        val letters = text.filter { it.isLetter() }
        if (letters.length < 4) return text
''', '''        val letters = text.filter { it.isLetter() }
        if (letters.length < 4) {
            // HM- went out uppercase and came back جلالة, an abbreviation.
            // But a short bubble is also a stat panel, so only a bubble
            // whose every token is a known word is cased, and never a kept
            // acronym or anything with a number: HM/OH/DIE/RUN are cased,
            // HP/MP/NPC/STR/AGI/EXP and "INT: 50" stay exactly as read.
            val tokens = LATIN_TOKEN.findAll(text)
                .map { it.value.lowercase().trim('\\'') }.toList()
            if (tokens.isEmpty() || text.any { it.isDigit() } ||
                tokens.any { it in KEEP_LATIN || !isCommonWord(it) }
            ) {
                return text
            }
        }
''')

# -------------------------------------- post-conditions, both sides
cleanup = read(CLEANUP)
for fragment in (
        # new behaviour
        'private fun localInterjection(source: String): String?',
        'private fun isSeamWordRepeat(word: String, sentence: String, previous: String?): Boolean',
        'private val WORD_PREFIXES = listOf(',
        'result[0] in WORD_PREFIXES',
        'result[1] !in FUNCTION_WORDS',
        'allowPrefix: Boolean = true',
        'it in COMMON_WORDS || it in WORDS || it in GLOSSARY',
        '"inhumans" to "غير البشر"',
        '"underworld" to "العالم السفلي"',
        '"hm" to "همم"',
        '"inthe" to "in the"',
        '"indanger" to "in danger"',
        'localInterjection(source)?.let { return it }',
        # confirmed behaviour that must survive
        '"franken" to "فرانكن"',
        '"zahara" to "زاهارا"',
        '"thedemon" to "the demon"',
        '"psht" to "بشت"',
        '"hmm" to "همم"',
        '"undead" to "غير ميت"',
        '"immortal" to "خالد"',
        '"hunter" to "صياد"',
        '"guild" to "نقابة"',
        'fun protectNamesDetailed(',
        'private fun hasEnglishMorphology(lower: String): Boolean',
        'fun guardOutput(source: String, translated: String): String',
        'out = normaliseMsa(out)',
        'fun quality(text: String): Double',
        'fun isStale(blocks: List<TranslateBlock>): Boolean',
        'fun hasDuplicateClause(text: String): Boolean',
        'exactFloor: Int = 4',
        '"hp", "mp", "xp", "ok", "id", "vs", "sfx", "npc"',
):
    assert fragment in cleanup, 'r64B post-condition missing: ' + fragment

# A duplicated map key compiles and silently overwrites, so the tables
# this patch grew are checked for one.
import re as _re
for _name in ('SFX', 'GLOSSARY', 'OCR_GARBLE'):
    _start = cleanup.index('private val %s' % _name)
    _block = cleanup[_start:cleanup.index('\n    )\n', _start)]
    _keys = _re.findall(r'"([^"]+)" to "', _block)
    _dupes = sorted({k for k in _keys if _keys.count(k) > 1})
    assert not _dupes, 'r64B duplicate %s keys: %s' % (_name, _dupes)
# The split dictionary is not grown: "humans" in WORDS is the bug itself.
_words = cleanup[cleanup.index('private val WORDS'):]
assert ' humans ' not in _words and ' inhuman' not in _words, 'r64B: WORDS grew'

print('r64 part B: prefixed words never split or name-protected, genre '
      'vocabulary in the glossary, lone interjections answered locally '
      'with their punctuation, one-word seam tail dropped on the source')
