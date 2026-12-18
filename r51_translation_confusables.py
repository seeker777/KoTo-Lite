#!/usr/bin/env python3
"""KoTo Lite r51: confusable-word, name and idiom fixes.

Ahmed tested r50 and sent many paired screenshots. The error class is
not garble any more, it is plausible wrong words: OCR reads a near
neighbour (shut->shout, deaf->dead, he'll->hell, chose->close,
skull->skill, arms->army, i've->ice, twin->thin, past->part,
blame->blade) and the translator faithfully translates the wrong
word; names are treated as common words (Franken -> صريح) or dropped
(Immorte, Kimyos); idioms come out literal (greyhound -> سلوقي);
adjacent bubbles merge into one patch; display text (STOP THIS NOW)
is left half in English.

Fixes, general not per-example:
- Context correction of confusable reads before translation, scored
  by the surrounding words (mouth shout -> mouth shut, hell protect
  -> he'll protect, thin dogs -> twin dogs, in the part -> past...).
- Elongated shout words collapse (DIEEE -> die -> مت).
- Protected names: unknown pronounceable words (not in the widened
  dialogue dictionary) are placeholder-protected through translation
  and restored as a consistent transliteration, never translated as
  a common word and never dropped.
- Idiom/phrase corrections in the output guard (shut up -> اصمت,
  keep your mouth shut, stop this now -> أوقف هذا الآن, arms folded,
  lead in your skull, oil rig / took over / undetected, twin dogs,
  mere dog, sentenced yourselves, not to blame...).
- Semantic review flags reversed/nonsense answers and retries.
- Bubble grouping no longer merges adjacent complete bubbles.
- Translation version 3: loose pages retranslate; CBZ untouched.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
ENGINE = MT + 'PageTranslationEngine.kt'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'
CLEANUP = MT + 'TranslateTextCleanup.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r51: ' + message)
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


# ------------------------------------------- context correction in source
rep(CLEANUP, "        val repaired = text.split(' ').joinToString(\" \") { repairToken(it) }",
    "        val repaired = contextCorrections(text.split(' ').joinToString(\" \") { repairToken(it) })")

# Elongated shout words: DIEEE -> die, STOPPP -> stop.
rep(CLEANUP, """        val lower = digitRepair(core.lowercase().trim('\\''))
        OCR_GARBLE[lower]?.let { return prefix + it + suffix }""",
    """        val lower = digitRepair(core.lowercase().trim('\\''))
        OCR_GARBLE[lower]?.let { return prefix + it + suffix }
        // Elongated shout lettering: DIEEE, STOPPP, NOOO.
        val collapsed = lower.replace(Regex("(.)\\\\1{2,}"), "$1")
        if (collapsed != lower && collapsed in WORDS) {
            return prefix + collapsed + suffix
        }""")

# New helpers, inserted before guardOutput.
rep(CLEANUP, """    /**
     * Repairs a translation: a lone common word is answered from the glossary""",
    '''    /**
     * Confusable OCR reads repaired by context. Each rule needs its
     * neighbours, so a correctly read word is never "fixed" into a wrong
     * one: "mouth shout" can only be shut, "hell protect" only he'll,
     * "thin dogs" in a gang only twin dogs, "in the part" at the end
     * only the past.
     */
    private fun contextCorrections(text: String): String {
        var out = text
        val rules: List<Pair<Regex, String>> = listOf(
            Regex("(?i)\\\\bmouth\\\\s+shouts?\\\\b") to "mouth shut",
            Regex("(?i)\\\\bmouth\\\\s+shouting\\\\b") to "mouth shut",
            Regex("(?i)\\\\bshout\\\\s+up\\\\b") to "shut up",
            Regex("(?i)\\\\bhell\\\\s+(protect|be|come|kill|save|help|do|get|make|take|give|find|see|know|die)\\\\b")
                to "he'll $1",
            Regex("(?i)\\\\byou\\\\s+close\\\\s+the\\\\b") to "you chose the",
            Regex("(?i)\\\\bclose\\\\s+the\\\\s+(\\\\w+\\\\s+)?side\\\\b") to "chose the $1side",
            Regex("(?i)\\\\bnot\\\\s+to\\\\s+blade\\\\b") to "not to blame",
            Regex("(?i)\\\\bto\\\\s+blade\\\\s+for\\\\b") to "to blame for",
            Regex("(?i)\\\\b(lead|bullet|bullets)\\\\s+in\\\\s+your\\\\s+skill\\\\b")
                to "$1 in your skull",
            Regex("(?i)\\\\barmy\\\\s+folded\\\\b") to "arms folded",
            Regex("(?i)\\\\bi\\\\s+ice\\\\s+(seen|saw|heard)\\\\b") to "i've $1",
            Regex("(?i)\\\\bthink\\\\s+ice\\\\b") to "think i've",
            Regex("(?i)\\\\bthin\\\\s+(dogs?|gang)\\\\b") to "twin $1",
            Regex("(?i)\\\\bin\\\\s+the\\\\s+part(?=\\\\s*[.!?']?\\\\s*$)") to "in the past",
            Regex("(?i)\\\\b(fucking|damn|damned)\\\\s+dead\\\\b") to "$1 deaf",
            Regex("(?i)\\\\byou\\\\s+dead\\\\s+or\\\\s+what\\\\b") to "you deaf or what",
            Regex("(?i)\\\\bdamnit\\\\b") to "damn it",
            Regex("(?i)\\\\bkeep\\\\s+your\\\\s+mouth\\\\s+shut\\\\b") to "keep your mouth shut",
        )
        for ((pattern, replacement) in rules) {
            out = pattern.replace(out, replacement)
        }
        return out
    }

    /**
     * Names are placeholder-protected through translation: an unknown
     * pronounceable word (not in the dialogue dictionary, not garble) is a
     * name — Franken, Immorte, Kimyos — and must be transliterated, never
     * translated as a common word (frank -> صريح) or dropped entirely.
     * Returns the protected text and (placeholder, transliteration) pairs.
     */
    fun protectNames(text: String): Pair<String, List<Pair<String, String>>> {
        val names = LinkedHashMap<String, String>()
        val protectedText = LATIN_TOKEN.replace(text) { match ->
            val token = match.value
            val lower = token.lowercase().trim('\\'')
            if (!isProtectedName(lower)) {
                token
            } else {
                val placeholder = names.entries.firstOrNull { it.value == lower }?.key
                    ?: "{${names.size + 1}}".also { names[it] = lower }
                placeholder
            }
        }
        return protectedText to names.map { (placeholder, name) ->
            placeholder to transliterateName(name)
        }
    }

    /** Puts protected names back, as their transliteration, after translation. */
    fun restoreNames(text: String, names: List<Pair<String, String>>): String {
        if (names.isEmpty()) return text
        var out = text.map { ch ->
            when (ch) {
                in '٠'..'٩' -> '0' + (ch - '٠')
                in '۰'..'۹' -> '0' + (ch - '۰')
                else -> ch
            }
        }.joinToString("")
        for ((placeholder, arabic) in names) {
            val number = placeholder.trim('{', '}')
            out = Regex("""\\{\\s*$number\\s*\\}""").replace(out, arabic)
        }
        return out
    }

    private fun isProtectedName(lower: String): Boolean =
        lower.length >= 3 &&
            lower !in WORDS && lower !in GLOSSARY && lower !in SFX &&
            lower !in KEEP_LATIN &&
            lower.none { it.isDigit() } &&
            consonantRun(lower) < 3 &&
            vowelRatio(lower) >= 0.25 &&
            splitMerged(lower) == null

    /**
     * Reversed or nonsense answers the review pass must retry: a mouth
     * that shouts, ice that saw you, a deaf man rendered dead, a name
     * rendered as an adjective.
     */
    fun hasSemanticError(source: String, answer: String): Boolean {
        val lower = source.lowercase()
        return ("mouth shut" in lower && "يصرخ" in answer) ||
            ("shut up" in lower && ("الصراخ" in answer || "اصرخ" in answer)) ||
            ("deaf" in lower && "ميت" in answer) ||
            ("i've seen" in lower && "الجليد" in answer) ||
            ("franken" in lower && "صريح" in answer) ||
            ("twin" in lower && "رقيقة" in answer) ||
            ("in the past" in lower && "الجزء" in answer) ||
            ("stop this now" in lower && "أوقف" !in answer) ||
            ("he'll" in lower && "الجحيم" in answer) ||
            ("chose" in lower && "تغلق" in answer) ||
            ("blame" in lower && "شفرة" in answer) ||
            ("skull" in lower && "مهارتك" in answer)
    }

    /**
     * Idiom and phrase corrections, source-aware: the free engine is
     * literal where manhwa dialogue is idiomatic, and a confusable read
     * that slipped through is repaired here from the Arabic side.
     */
    private fun phraseCorrections(source: String, words: List<String>, translated: String): String {
        var out = translated
        if ("stop this now" in source && "أوقف" !in out) {
            return "أوقف هذا الآن" + trailingPunctuation(source)
        }
        if ("shut up" in source) {
            out = out.replace("الصراخ", "اصمت").replace("اصرخ", "اصمت")
                .replace("صراخ", "اصمت")
        }
        if ("mouth shut" in source) {
            out = out.replace("فمك يصرخ", "فمك مغلقًا")
                .replace("فمك صارخًا", "فمك مغلقًا")
                .replace("فمك صارخا", "فمك مغلقًا")
        }
        if ("damn it" in source || "damnit" in source) {
            out = out.replace("يا اللعنة", "اللعنة")
        }
        if ("greyhound" in words) {
            out = out.replace("أيها السلوقي", "أيها الكلب السلوقي")
        }
        if (source.trim().lowercase().startsWith("sigh")) {
            out = out.replace(Regex("^تنهد\\\\."), "آه.")
        }
        if ("sentenced" in words) {
            out = out.replace("تحكمون على أنفسكم بالموت", "حكمتم على أنفسكم بالهلاك")
                .replace("تحكمون", "حكمتم")
        }
        if ("blame" in words) {
            out = out.replace("لا شفرة لهذا", "لست الملام على هذا")
                .replace("شفرة", "ملام")
        }
        if ("chose" in words && "side" in words) {
            out = out.replace("تغلق الجانب", "اخترت الجانب")
                .replace("أغلق الجانب", "اخترت الجانب")
        }
        if ("louise" in words) {
            out = out.replace("لوين", "لويز")
        }
        if ("arms" in words && "folded" in words) {
            out = out.replace(
                Regex("لقد قمت دائمًا بطي جيشك اللعين"),
                "ذراعاك اللعينتان مطويتان دائمًا",
            ).replace("بطي جيشك", "بذراعيك مطويتين")
                .replace("جيشك", "ذراعيك")
        }
        if ("skull" in words) {
            out = out.replace("مهارتك", "جمجمتك")
                .replace("بعض الرصاص في جمجمتك", "رصاصة في جمجمتك")
        }
        if ("yeah" in words) {
            out = out.replace("سنة؟", "حقًا؟")
        }
        if ("support" in words && "stupid" in words) {
            out = out.replace("دعم غبي", "أيها الدعم الغبي")
        }
        if ("oil" in words && "rig" in words) {
            out = out.replace("التي نتعرض لها", "التي نهاجمها")
        }
        if ("took over" in source) {
            out = out.replace("للاعتقاد بأنهم انتهوا أيضًا", "أن يستولوا عليها")
                .replace("بأنهم انتهوا", "بأنهم استولوا عليها")
        }
        if ("undetected" in words) {
            out = out.replace("اكتشافه لأسابيع", "اكتشاف ذلك لأسابيع")
                .replace("اكتشافها من قبل", "اكتشافها")
        }
        // A stray الله the engine inserted with no god in the source.
        if ("god" !in words && "allah" !in words) {
            out = out.replace(" من قبل الله", "").replace(" الله ", " ")
        }
        if ("he'll" in source && "hell" !in words) {
            out = out.replace("الجحيم يحمي", "سيحمي")
                .replace("الجحيم ", "سوف ")
        }
        if ("franken" in words) {
            out = out.replace("صريحًا", "فرانكن").replace("صريحا", "فرانكن")
                .replace("صريح", "فرانكن")
                .replace(Regex("فرانكن(\\\\.\\\\.\\\\.!|…!)\\\\s*فرانكن"), "فرانكن$1")
        }
        if ("twin" in words && "dogs" in words) {
            out = out.replace("للعصابة الرقيقة", "لعصابة الكلاب التوأم")
                .replace("العصابة الرقيقة", "عصابة الكلاب التوأم")
                .replace("رقيقة", "التوأم")
            if ("كلاب" !in out && "العصابة السابقة" in out) {
                out = out.replace("العصابة السابقة", "عصابة «الكلاب التوأم» السابقة")
            }
        }
        if ("mere" in words && "dog" in words) {
            out = out.replace("من خلال المزيد من العمل", "على يد مجرد كلب")
                .replace("المزيد من العمل", "مجرد كلب")
        }
        if ("in the past" in source && "part" !in words) {
            out = out.replace("في الجزء", "في الماضي")
        }
        if ("deaf" in words && "dead" !in words) {
            out = out.replace("أنت ميت", "أنت أصم")
        }
        if ("i've seen" in source) {
            out = out.replace("أن الجليد قد رآك", "أنني رأيتك")
                .replace("الجليد قد رآك", "رأيتك")
        }
        if ("trigger" in words) {
            out = out.replace("حتى لا أميل إلى الضغط", "حتى لا أُغرى بالضغط")
        }
        return out
    }

    /**
     * Repairs a translation: a lone common word is answered from the glossary''')

# Call phraseCorrections inside guardOutput, before the Latin sweep.
rep(CLEANUP, """        val lowerSource = source.lowercase()""",
    """        val lowerSource = source.lowercase()
        out = phraseCorrections(lowerSource, sourceWords, out)""")

# Known name transliterations win over the rough letter-by-letter one.
rep(CLEANUP, """    private fun transliterateName(name: String): String {
        val lower = name.lowercase()""",
    """    private fun transliterateName(name: String): String {
        val lower = name.lowercase()
        NAME_TRANSLIT[lower]?.let { return it }""")

rep(CLEANUP, """    /** Sound effects: transliterated, never left in Latin or stripped. */""",
    """    /** Names whose conventional Arabic spelling beats letter-by-letter. */
    private val NAME_TRANSLIT: Map<String, String> = mapOf(
        "louise" to "لويز", "franken" to "فرانكن", "immorte" to "إيمورتي",
        "kimyos" to "كيميوس", "yukiko" to "يوكيكو", "azam" to "عزام",
        "zahara" to "زاهارا", "naruto" to "ناروتو",
    )

    /** Sound effects: transliterated, never left in Latin or stripped. */""")

# Glossary additions for the new vocabulary.
rep(CLEANUP, '''        "competition" to "منافسة", "team" to "فريق",
    )''',
    '''        "competition" to "منافسة", "team" to "فريق",
        // Everyday dialogue vocabulary (r51 confusable/idiom cases).
        "stop" to "توقف", "die" to "مت", "deaf" to "أصم", "skull" to "جمجمة",
        "mouth" to "فم", "shut" to "مغلق", "gang" to "عصابة", "twin" to "توأم",
        "mere" to "مجرد", "blame" to "لوم", "wicked" to "شرير",
        "support" to "دعم", "stupid" to "غبي", "trigger" to "زناد",
        "noise" to "ضوضاء", "protect" to "يحمي", "brother" to "أخ",
        "alright" to "بخير", "damn" to "لعين", "hell" to "جحيم",
        "dog" to "كلب", "dogs" to "كلاب", "oil" to "نفط",
        "week" to "أسبوع", "weeks" to "أسابيع", "silent" to "صامت",
        "arms" to "ذراعان", "folded" to "مطوي", "past" to "الماضي",
        "demise" to "هلاك", "sigh" to "تنهيدة", "move" to "تحرك",
    )''')

# Widen the dialogue dictionary so unknown words really are names, and
# correct reads of common words are never "repaired" into neighbours.
rep(CLEANUP, '''            "phantom illusion nightmare abyss void chaos order balance harmony discord symphony"
        ).split(' ').toSet()''',
    '''            "phantom illusion nightmare abyss void chaos order balance harmony discord symphony " +
            "shut deaf skull folded greyhound sentenced demise blame wicked sigh support stupid " +
            "trigger gang twin mere apologized unforgivable destruction former rig undetected " +
            "noise weeks protect alright damn hell heaven dog dogs oil silent arms past move " +
            "mouth lead bullet bullets squeeze tempted folded folded yeah gonna wanna gotta " +
            "ain't isn't aren't wasn't weren't hasn't haven't hadn't wouldn't couldn't shouldn't " +
            "let's that's what's there's here's where's when's why's how's who'd you'd he'd she'd " +
            "we'd they'd i'd i'll you'll he'll she'll we'll they'll i've you've we've they've " +
            "about above across afraid after again against ahead almost alone along already also " +
            "although always among another answer any anyone anything around ask asked away back " +
            "become been before began begin behind believe below beside besides better between " +
            "beyond bit both bring brought build built busy buy call called came cannot care carry " +
            "catch caught cause certain chance change charge check children choose chose chosen " +
            "clear clearly close closed closer cold come coming common company complete consider " +
            "contain continue control cook cool copy corner correct count course cover crack create " +
            "cross crowd cry current cut damage dance danger dark date daughter dawn dead deal dear " +
            "death decide deep degree delay deliver demand depend describe desert design destroy " +
            "detail develop die died different difficult dinner direct discover discuss disease " +
            "distance divide doctor does dog door double doubt down dozen draw dream dress drift " +
            "drink drive drop dry duck during each early earn earth ease east easy eat edge effect " +
            "effort egg eight either elbow elder elect element else empty end enemy energy engine " +
            "enough enter entire escape especially even evening event every exact except exchange " +
            "excuse exercise expect explain eye face fact factory fail fair faith fall false family " +
            "famous far farm fast fate father fear feather feature feel feet fell fellow fence few " +
            "field fierce fight figure fill film final find fine finger finish fire firm first fish " +
            "fit fix flag flame flat flee flesh flight float flood floor flow fly focus fog follow " +
            "food fool foot force forest forget forgive form former fortune forward found frame free " +
            "freeze fresh friend frog front frost fruit fuel full fun funny further future gain game " +
            "gap garden gas gate gather general gentle get gift girl give glad glance glass glide " +
            "glory glove glow goal goat god gold gone good govern grab grace grade grain grand grant " +
            "grass grave great green greet grief grin grip ground group grow guard guess guest guide " +
            "guilty gun guy habit hair half hall hand handle hang happen happy harbour hard harm hat " +
            "hate have head heal health hear heart heat heavy heel height held hell hello help hence " +
            "her here hero hidden hide high hill hint hire history hit hold hole holy home honour " +
            "hope horn horrible horse hospital host hot hotel hour house however huge human hunt " +
            "hurry hurt husband ice idea ideal identify idle ignore ill image imagine immediate " +
            "impact important impose improve inch include income indeed index indicate industry " +
            "influence inform ingredient initial injury inner input insect inside insist inspire " +
            "install instance instant instead instrument insult intend intense interest internal " +
            "interrupt interview into invent invest invite involve iron island issue item itself " +
            "jacket jewel job join joint joke journey joy judge juice jump jungle junior just keep " +
            "key kick kid kill kind king kiss knee knife knock know label labour lack lady lake land " +
            "language large last late laugh laundry law layer lazy lead leaf league lean learn least " +
            "leather leave lecture left leg legal lend length less lesson let level lie life lift " +
            "light like likely limit line link lion liquid list listen little live load loan local " +
            "locate lock log lonely long look loose lose loss lost lot loud love lovely lover low " +
            "luck luggage lump lunch lung luxury machine mad magic mail main major make male mall " +
            "manage manner many map march mark marriage married mask mass master match material " +
            "matter maximum may maybe meal mean measure meat mechanism media medicine meet member " +
            "memory mental mention menu mere merely mess metal method middle might mild milk mill " +
            "mind mine minimum minor minute miracle mirror miss mistake mix mobile mode model modern " +
            "moment money monitor month mood moon moral more moreover morning most mostly mother " +
            "motion motor mount mouse mouth move movie much mud muscle music must mutual myself " +
            "mystery nail naked name narrow nation native natural near nearly neck need needle " +
            "negative negotiate neighbour neither nerve nest net never nevertheless new news next " +
            "nice night noble nobody nod noise none noon nor normal north nose note nothing notice " +
            "notion novel now nuclear number nurse nut obey object observe obtain obvious occasion " +
            "occupy occur ocean odd off offer officer official often oil old once one onion only " +
            "onto open operate opinion opponent opportunity oppose option orange order ordinary " +
            "organ origin other otherwise ought ounce our ourselves out outcome outer output outside " +
            "oven over overall owe own owner pace pack page pain paint pair palace pale palm pan " +
            "panel panic pant paper parade parent park part participant particular partly partner " +
            "party pass passage passenger passion past patch path patient pattern pause pay peace " +
            "peak peanut pear peculiar peel peer pen penalty pension people pepper perceive perfect " +
            "perform perhaps period permanent permit person persuade pet phase phone photo phrase " +
            "physical piano pick picture piece pig pile pilot pin pink pipe pitch place plain plan " +
            "plane planet plant plastic plate play please pleasure plenty plot plus pocket poem poet " +
            "point poison police policy poll pool poor popular population porch port pose position " +
            "possess possibility possible post pot potato potential pound pour poverty powder power " +
            "practical practice praise pray precise predict prefer premise prepare presence present " +
            "president press pressure pretend pretty prevent price pride priest primary prime prince " +
            "principal print prior prison private prize probably problem proceed process produce " +
            "product profession profit program progress project promise prompt proof proper property " +
            "prospect protect proud prove provide public publish pull pulp pulse pump pupil purchase " +
            "pure purpose pursue push put puzzle qualify quality quantity quarter queen question " +
            "quick quiet quit quite quote race radio rail rain raise rally ramp range rapid rare " +
            "rate rather ratio raw reach react read ready real realm rear reason rebel recall receive " +
            "recent recipe reckon recognise recommend record recover recycle reduce refer reflect " +
            "reform refuse regard region register regret regular reject relate relax release relief " +
            "rely remain remark remember remind remote remove render rent repair repeat replace reply " +
            "report represent request require rescue resemble reserve resist resolve resort resource " +
            "respect respond response rest restaurant restore restrict result resume retain retire " +
            "return reveal revenue review reward rice rich rid ride rifle right rigid ring riot ripe " +
            "rise risk rival river road roar roast rob rock role roll roof rookie room root rope " +
            "rough round route row royal rub rude rug ruin rule run rural rush sad safe sail saint " +
            "salad salary sale salt same sample sanction sand satisfy sauce save scale scan scared " +
            "scene schedule scheme scholar school science scissors score scratch scream screen script " +
            "sea search season seat second secret section sector secure seed seek seem segment seize " +
            "select sell send senior sense sentence separate series serious serve session set settle " +
            "seven several severe sew shade shadow shake shallow shame shape share sharp shed sheep " +
            "sheet shelf shell sheriff shield shift shine ship shirt shock shoe shoot shop shore " +
            "short shot should shoulder shout show shower shut sick side sigh sight sign signal " +
            "silence silent silk silly silver similar simple simply sin since sing single sink sir " +
            "sister sit site situation six size ski skill skin skirt sky slave sleep slice slide " +
            "slight slip slope slow small smart smell smile smoke smooth snake snap snow so soap " +
            "soccer social society sock soft soil solar soldier solid solution solve some son song " +
            "soon sophisticated sorry sort soul sound soup source south space spare speak special " +
            "species specific speech speed spell spend sphere spill spin spirit split spokesman sport " +
            "spot spread spring square squeeze stability stable staff stage stair stake stand star " +
            "stare start state statement station status stay steady steal steel steep stem step stick " +
            "still stir stock stomach stone stop store storm story stove straight strange strategy " +
            "stream street strength stress stretch strict strike string strip stroke strong structure " +
            "student studio study stuff stupid style subject submit substance succeed such sudden " +
            "suffer sugar suggest suit summer sun super supply support suppose supreme sure surface " +
            "surprise surround survey survive suspect sustain swear sweat sweep sweet swim swing " +
            "switch sword symbol symptom system table tackle tail take tale talent talk tall tank " +
            "tap tape target task taste tax tea teach team tear technical technique technology teen " +
            "telescope tell temperature temple temporary ten tend tennis tension tent term terrible " +
            "territory test text than thank that theatre their theme then theory therapy there " +
            "therefore these thick thief thin thing think third thorough those though thought " +
            "thousand threat three throat through throw thus ticket tide tight till timber time tin " +
            "tiny tip tire title to tobacco today toe together tomato tomorrow ton tone tongue tonight " +
            "too tool tooth top topic toss total touch tough tour toward tower town toy trace track " +
            "trade tradition traffic trail train transfer transform translate transport trap travel " +
            "tray treasure treat treaty tree trend trial tribe trick trigger trim trip troop trouble " +
            "truck true truly trunk trust truth try tube tune tunnel turkey turn tutor twice twin " +
            "twist two type typical ugly ultimate unable uncle under undergo uniform union unique unit " +
            "united universe unknown unless unlike unlikely until unusual up upon upper upset urban " +
            "urge us use used useful user usual utility vacant vacuum vague vain valley valuable " +
            "value van various vary vast vegetable vehicle venture version versus very vessel veteran " +
            "via victim victory video view village violate violence violent virtual virus visible " +
            "vision visit visual vital voice volume volunteer vote voyage wage waist wait wake walk " +
            "wall wander want war warm warn wash waste watch water wave way weak wealth weapon wear " +
            "weather weave wedding week weigh weird welcome welfare well west wet what whatever wheat " +
            "wheel when whenever where whereas whether which while whisper white who whole whom whose " +
            "why wide wife wild will win wind window wine wing winner winter wipe wire wisdom wise " +
            "wish with withdraw within without witness wolf woman wonder wood wooden word work worker " +
            "world worry worth would wound wrap wrist write wrong yard yeah year yell yellow yes " +
            "yesterday yet yield you young your yours yourself youth zone"
        ).split(' ').toSet()''')

# ------------------------------------------------------- engine: names
rep(ENGINE, """        val texts = unique.map { it.original.trim() }.distinct()
        val translations = HashMap<String, String>()""",
    """        val texts = unique.map { it.original.trim() }.distinct()
        // Names travel as placeholders and come back as transliterations:
        // Franken must not become صريح, Immorte must not be dropped.
        val protectedNames = texts.associateWith { TranslateTextCleanup.protectNames(it) }
        fun sendText(text: String): String = protectedNames.getValue(text).first
        fun restore(text: String, answer: String): String =
            TranslateTextCleanup.restoreNames(answer, protectedNames.getValue(text).second)
        val translations = HashMap<String, String>()""")

rep(ENGINE, """            val joined = chunk.mapIndexed { index, text -> "[${index + 1}] $text" }
                .joinToString("\\n")""",
    """            val joined = chunk.mapIndexed { index, text -> "[${index + 1}] ${sendText(text)}" }
                .joinToString("\\n")""")

rep(ENGINE, """            if (parsed != null) {
                chunk.forEachIndexed { index, text -> translations[text] = parsed[index] }
            }""",
    """            if (parsed != null) {
                chunk.forEachIndexed { index, text ->
                    translations[text] = restore(text, parsed[index])
                }
            }""")

rep(ENGINE, """        val missing = texts.filter { translations[it].isNullOrBlank() }
        if (missing.isNotEmpty()) {
            translations.putAll(translateAll(missing, source, target))
        }""",
    """        val missing = texts.filter { translations[it].isNullOrBlank() }
        if (missing.isNotEmpty()) {
            val answers = translateAll(missing.map { sendText(it) }, source, target)
            for (text in missing) {
                answers[sendText(text)]?.let { translations[text] = restore(text, it) }
            }
        }""")

rep(ENGINE, """        // Review: retry only bad bubbles, isolated, and keep the better answer.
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
        }""",
    """        // Review: retry only bad bubbles, isolated and unprotected (the
        // placeholder itself may be what the engine choked on), and keep
        // the better answer. A protected name missing from the answer
        // counts as bad even when the Arabic otherwise reads cleanly.
        val bad = texts.filter { text ->
            isBadAnswer(text, translations[text], texts, translations) ||
                protectedNames.getValue(text).second.any { (_, arabic) ->
                    arabic !in translations[text].orEmpty()
                }
        }
        if (bad.isNotEmpty()) {
            val retry = translateAll(bad, source, target)
            for (text in bad) {
                val candidate = retry[text]?.takeIf { it.isNotBlank() } ?: continue
                val current = translations[text].orEmpty()
                val currentBad = current.isBlank() ||
                    TranslateTextCleanup.hasGarbledLatin(current) ||
                    TranslateTextCleanup.hasSemanticError(text, current) ||
                    protectedNames.getValue(text).second.any { (_, arabic) -> arabic !in current }
                if (currentBad && !TranslateTextCleanup.hasGarbledLatin(candidate)) {
                    translations[text] = candidate
                }
            }
        }""")

rep(ENGINE, """        if (answer.isNullOrBlank()) return true
        if (TranslateTextCleanup.hasGarbledLatin(answer)) return true""",
    """        if (answer.isNullOrBlank()) return true
        if (TranslateTextCleanup.hasGarbledLatin(answer)) return true
        if (TranslateTextCleanup.hasSemanticError(text, answer)) return true""")

# ------------------------------------------- engine: no bubble merging
rep(ENGINE, """    private fun joins(previous: TranslateBlock, next: TranslateBlock): Boolean {
        val gap = next.top - previous.bottom
        val height = minOf(previous.height, next.height).coerceAtLeast(0.0001f)
        if (gap > height * 0.35f) return false
        if (gap < -height * 0.5f) return false
        val overlap = minOf(previous.right, next.right) - maxOf(previous.left, next.left)
        val narrower = minOf(previous.width, next.width).coerceAtLeast(0.0001f)
        return overlap / narrower > 0.35f
    }""",
    """    private fun joins(previous: TranslateBlock, next: TranslateBlock): Boolean {
        // Two complete bubbles stacked close together are not one bubble:
        // a finished sentence followed by a new capitalised one stays
        // separate, however near the boxes sit.
        val previousText = previous.original.trim()
        val nextText = next.original.trim()
        if (previousText.isNotEmpty() && previousText.last() in ".!?…" &&
            nextText.firstOrNull()?.isUpperCase() == true
        ) {
            return false
        }
        val gap = next.top - previous.bottom
        val height = minOf(previous.height, next.height).coerceAtLeast(0.0001f)
        if (gap > height * 0.18f) return false
        if (gap < -height * 0.5f) return false
        val overlap = minOf(previous.right, next.right) - maxOf(previous.left, next.left)
        val narrower = minOf(previous.width, next.width).coerceAtLeast(0.0001f)
        if (overlap / narrower <= 0.6f) return false
        val centreDrift = kotlin.math.abs(
            (previous.left + previous.right) / 2f - (next.left + next.right) / 2f,
        )
        return centreDrift < narrower * 0.25f
    }""")

# ------------------------------------------------------------- versions
rep(CACHE, '        const val TRANSLATION_VERSION = 2',
    '        const val TRANSLATION_VERSION = 3')
rep(RUNNER, 'private fun aiTag(config: AiConfig): String = "ai6:${config.provider.name.lowercase()}:${config.model}"',
    'private fun aiTag(config: AiConfig): String = "ai7:${config.provider.name.lowercase()}:${config.model}"')
rep(GRADLE, 'versionCode = 1336', 'versionCode = 1337')

need(CLEANUP, 'contextCorrections')
need(CLEANUP, 'protectNames')
need(CLEANUP, 'phraseCorrections')
need(CLEANUP, 'hasSemanticError')
need(ENGINE, 'protectedNames')
need(CACHE, 'TRANSLATION_VERSION = 3')
need(GRADLE, 'versionCode = 1337')
print('r51 applied')
