#!/usr/bin/env python3
"""KoTo Lite r68: bubble look back to r65, cache invalidation only.

Ahmed on his phone: r66/r67 did not fix the split Korean box, and r67 made
our bubbles bigger than before the last two changes ("\u0627\u0644\u0641\u0642\u0627\u0639\u0647 \u0628\u062a\u0627\u0639\u062a\u0646\u0627 \u0628\u0642\u062a
\u0627\u0643\u0628\u0631"). His instruction: the bubble look MUST return to yesterday's last
update (r64/r65), regardless; a grouping fix only if it does not change
that look. The exact source pages cannot be fetched and proved here, so
r68 keeps NO enclosure or grouping change at all.

How the revert is done, so it is exact rather than approximate: manga_build.sh
no longer invokes r66_enclosure_grouping.py or r67_box_fallback_cache.py.
The chain is therefore the r65 chain byte for byte through r65 (instant
delete, current icon blue/light-blue included), and this script is the only
addition. It touches TranslateCache.kt and TranslateRunner.kt only -- never
TranslateBlock.kt (grouping), PageTranslationEngine.kt (grouping call) or
TranslateRenderer.kt (patch size, text size cap, border handling) -- so
grouping, patch, text size and borders are the r65 code itself, not a
reconstruction of it. The split-box grouping is intentionally NOT changed:
a box that split in r65 can still split in r68.

What is kept from r67, verbatim, is only its cache/deletion section:
clearChapter takes page ids from manifest, order file and the archive,
deletes fast and AI keys, both overlays, both source languages (en/ko),
no-text marks and the archive; in-memory Done/Skipped states for the
chapter reset to Idle (and any Done pointing at a vanished file with them);
hydrate checks an AI page's translation version exactly like the fast one;
a chapter run accepts a remembered Done only when its file is readable AND
the stored fast page is current, a Skipped only when a no-text mark backs
it, and a fast-only chapter run never short-circuits on an AI page it
cannot pack. Diagnostics from r67 that lived in the enclosure code go with
it; the two stale-state records in the runner stay.

TRANSLATION_VERSION 6 (r65) -> 9, past r67's 8: loose/pinned pages drawn by
r66/r67 retranslate once with the r65 look. An archived CBZ chapter still
keeps its pages until Ahmed deletes or translates it again -- and deletion
now really clears it. Speed: no enclosure flood, no rectangle scan, no new
OCR, no new request; the only extra work is deletion enumerating keys.
Gemini kept for reader pages, chapters on the free keyless engine.
"""
import sys

MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
CACHE = MT + 'TranslateCache.kt'
RUNNER = MT + 'TranslateRunner.kt'


def die(message):
    print('r68: ' + message)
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


if 'chapterPageIds' in read(CACHE):
    print('r68: already applied, refusing to apply it twice')
    sys.exit(0)

# Guard the revert itself: if enclosure code ever re-enters the chain before
# this script, fail the build loudly instead of shipping the r66/r67 look.
for path, symbols in (
    (MT + 'TranslateBlock.kt', ('BubbleEnclosure', 'rectBorder', 'bubbleShape')),
    (MT + 'TranslateRenderer.kt', ('bubbleShape', 'enclosed')),
    (MT + 'PageTranslationEngine.kt', ('BubbleEnclosure',)),
):
    text = read(path)
    for symbol in symbols:
        if symbol in text:
            die(f'{path}: enclosure symbol {symbol} present; r68 must be the r65 look')

# ============================================ deletion and stale pages
# (verbatim from r67's cache section; its enclosure/rectangle/renderer
# sections are deliberately absent)
rep(CACHE, '''    fun key(pageId: Long, overlay: Boolean, engine: String): String {
        val raw = "$VERSION|$pageId|${TranslateSettings.sourceLanguage()}|${TranslateSettings.TARGET_LANGUAGE}|$overlay|$engine"
        val digest = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }''', '''    fun key(pageId: Long, overlay: Boolean, engine: String): String =
        keyFor(pageId, overlay, engine, TranslateSettings.sourceLanguage())

    private fun keyFor(pageId: Long, overlay: Boolean, engine: String, language: String): String {
        val raw = "$VERSION|$pageId|$language|${TranslateSettings.TARGET_LANGUAGE}|$overlay|$engine"
        val digest = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }''')

rep(CACHE, '''    /** Forgets everything stored for one chapter: its pages, its page list and its marker. */
    fun clearChapter(chapterId: Long): Int {
        forgetNames()
        val pages = manifest(chapterId).orEmpty()
        var removed = 0
        val counted = HashSet<String>()
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, "fast")
                if ((File(pinnedRoot, "$key.jpg").isFile || File(scratchRoot, "$key.jpg").isFile) &&
                    counted.add(key)
                ) {
                    removed++
                }
                delete(key)
            }
            File(scratchRoot, noTextName(pageId)).delete()
        }''', '''    /**
     * Every page id this chapter is known by: the manifest, the order file
     * that survives packing, and the archive's own page list. An archived
     * chapter often has no manifest left, and deletion that only read the
     * manifest left its no-text marks and AI pages behind.
     */
    fun chapterPageIds(chapterId: Long): List<Long> = (
        manifest(chapterId).orEmpty() + readOrderFile(chapterId).orEmpty() +
            archive.readOrder(chapterId).orEmpty()
        ).distinct()

    /**
     * Forgets everything stored for one chapter: its pages in every form
     * they were stored -- fast and AI keys, both overlays, both source
     * languages, no-text marks -- its page lists, its marker and its
     * archive. Deleting only the current language's fast keys is how a
     * chapter deleted more than once came back with the same old page:
     * the AI page survived, and hydrate preferred it.
     */
    fun clearChapter(chapterId: Long, extraEngines: List<String> = emptyList()): Int {
        forgetNames()
        val pages = chapterPageIds(chapterId)
        val engines = (listOf("fast") + extraEngines).distinct()
        var removed = 0
        val counted = HashSet<String>()
        for (pageId in pages) {
            for (language in arrayOf("en", "ko")) {
                for (overlay in booleanArrayOf(false, true)) {
                    for (engine in engines) {
                        val key = keyFor(pageId, overlay, engine, language)
                        if ((File(pinnedRoot, "$key.jpg").isFile ||
                                File(scratchRoot, "$key.jpg").isFile) && counted.add(key)
                        ) {
                            removed++
                        }
                        delete(key)
                    }
                }
            }
            File(scratchRoot, noTextName(pageId)).delete()
        }''')

rep(CACHE, "        const val TRANSLATION_VERSION = 6", '''        // r68: grouping and drawing are back exactly to r65 (r66/r67
        // enclosure grouping and whole-interior patch removed, not
        // adjusted), and deletion really clears every stored form.
        // 9, past r67's 8, so loose and pinned pages drawn by r66/r67
        // (tv 7/8) retranslate once with the r65 look; an archived CBZ
        // chapter keeps its pages until it is deleted or translated again.
        const val TRANSLATION_VERSION = 9''')

# runner: AI version check, no AI short-circuit in a chapter, real deletion
rep(RUNNER, '''            store.read(aiKey)?.takeUnless {
                !store.isArchivedKey(aiKey) && TranslateTextCleanup.isStale(it.first)
            }?.let { hit ->''', '''            // Exactly like the fast page below: an AI page from an older
            // translation layer retranslates. Checking only garble here is
            // how a pre-fix AI page was shown forever, however often the
            // chapter was deleted and translated again.
            store.read(aiKey)?.takeUnless {
                !store.isArchivedKey(aiKey) &&
                    (TranslateTextCleanup.isStale(it.first) || !store.isTranslationCurrent(aiKey))
            }?.let { hit ->''')

rep(RUNNER, '''        val key = aiKey?.takeIf { store.read(it) != null } ?: fastKey''',
    '''        val key = aiKey?.takeIf { store.isTranslationCurrent(it) && store.read(it) != null }
            ?: fastKey''')

rep(RUNNER, '''    /** Forgets one chapter's translation, so it can be translated again from scratch. */
    fun clearChapter(context: Context, chapterId: Long) {
        val store = cache(context)
        val removed = store.clearChapter(chapterId)
        ChapterTranslationStatus.clear(chapterId)''',
'''    /**
     * Every AI key tag a stored page can still be read under: the current
     * tag for both providers and for the chosen and default models, whether
     * or not an AI engine is selected right now. Older tag versions hash to
     * keys nothing reads any more.
     */
    private fun storedAiTags(context: Context): List<String> {
        val models = setOf(
            TranslateSettings.aiModel(context),
            TranslateSettings.DEFAULT_GEMINI_MODEL,
            TranslateSettings.DEFAULT_OPENAI_MODEL,
        )
        return AiProvider.values().flatMap { provider ->
            models.map { model -> "ai8:${provider.name.lowercase()}:$model" }
        }
    }

    /** Forgets one chapter's translation, so it can be translated again from scratch. */
    fun clearChapter(context: Context, chapterId: Long) {
        val store = cache(context)
        val pages = store.chapterPageIds(chapterId)
        val removed = store.clearChapter(chapterId, storedAiTags(context))
        // The files are gone, so the remembered states go too: a Done kept
        // in memory made the re-run skip the page, and a Done under a local
        // offline page id can point at an extract that no longer exists.
        for (pageId in pages) TranslateStore.set(pageId, TranslateState.Idle)
        for ((pageId, state) in TranslateStore.all()) {
            if (state is TranslateState.Done && !state.imageUri.isReadable()) {
                TranslateStore.set(pageId, TranslateState.Idle)
            }
        }
        ChapterTranslationStatus.clear(chapterId)''')

rep(RUNNER, '''                if (!force) {
                    val hit = hydrate(context, page.id) as? TranslateState.Done''',
'''                // A fast-only chapter run must produce the fast page it
                // packs: hydrating here could hand it an AI page instead
                // and the chapter would count a page it never stored. Its
                // current fast pages were already checked by the caller.
                if (!force && !fastOnly) {
                    val hit = hydrate(context, page.id) as? TranslateState.Done''')

rep(RUNNER, '''        repeat(2) { attempt ->
            val state = TranslateStore.mutable(page.id)
            if (state.value is TranslateState.Done) {
                preloaded?.let { if (!it.isRecycled) it.recycle() }
                return PageOutcome.DONE
            }
            if (state.value is TranslateState.Skipped) {
                preloaded?.let { if (!it.isRecycled) it.recycle() }
                return PageOutcome.SKIPPED
            }''', '''        repeat(2) { attempt ->
            val state = TranslateStore.mutable(page.id)
            val remembered = state.value
            if (remembered is TranslateState.Done) {
                // Only a Done whose file is still there AND whose stored
                // fast page is current is done. A remembered Done from
                // before a deletion, or an AI page with no fast page to
                // pack, is work, not a result.
                if (remembered.imageUri.isReadable() && store.hasCurrentPage(cachedKey)) {
                    preloaded?.let { if (!it.isRecycled) it.recycle() }
                    return PageOutcome.DONE
                }
                state.value = TranslateState.Idle
                TranslateStore.record("stale done page=${page.id} retranslating")
            }
            if (state.value is TranslateState.Skipped) {
                // A no-text mark would have settled this page above, so a
                // Skipped with nothing behind it is a leftover state.
                state.value = TranslateState.Idle
                TranslateStore.record("stale skipped page=${page.id} retranslating")
            }''')

print('r68: r65 grouping/rendering untouched (enclosure symbols absent),')
print('r68: deletion clears AI/no-text/states, hydrate currency, TV9')
