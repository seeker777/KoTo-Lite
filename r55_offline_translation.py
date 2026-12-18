#!/usr/bin/env python3
"""KoTo Lite r55: downloaded+translated chapters show translation offline.

Ahmed (r54): offline, chapters with downloaded+translated badges open with
the English original pages, no Arabic. Online they read translated.

Mechanism: a translated page is stored under a key hashed from the page id
it had when it was translated (the source's page id). Offline the same
chapter is opened from its downloaded copy, whose pages carry local ids
(hash of the local entry uri) -- a different id for the same page, so the
translation lookup misses and, with no network to re-translate, the reader
draws the original. r53/r54 made this easier to hit: a local chapter whose
entries are flagged missing is handed to the source fallback, which offline
answers from a stored remote page list (originals), instead of reading the
downloaded copy that is right there on disk.

Fix, general:
- ChaptersLoader: a downloaded chapter with pages on disk is read from disk
  offline even if some entries are flagged missing (zero network), and if
  the source fallback cannot answer, the local copy is used instead of a
  dead end. The r54 deleted-files fallback is preserved: no local pages at
  all still loads from the source (chapter 171 confirmed working).
- Translation lookup by chapter + page index as a fallback when the page id
  form differs (local vs remote): the chapter's page order is remembered
  (order file beside the manifest, and a .pages.txt entry inside the CBZ
  from now on); for archives packed before this, the order is recovered
  from the manifest or from a stored page list whose ids' keys are the
  archive's keys. Hydrate/translatedUri take chapterId+index from the
  reader page, so the archived Arabic page is found with no network.
- Offline submit no longer starts a doomed re-translation that overwrites
  state; it only hydrates what is on disk. Force still works.
- Diagnostics recorded for the chosen page source and index cache hits.
"""
import sys

BASE = 'app/src/main/kotlin/org/skepsun/kototoro/'
LOADER = BASE + 'reader/domain/ChaptersLoader.kt'
CACHE = BASE + 'reader/mangatranslate/TranslateCache.kt'
ARCHIVE = BASE + 'reader/mangatranslate/TranslateArchive.kt'
RUNNER = BASE + 'reader/mangatranslate/TranslateRunner.kt'
VM = BASE + 'reader/mangatranslate/TranslateViewModel.kt'
PIPELINE = BASE + 'reader/ui/compose/ComposeReaderImagePipeline.kt'
COMPONENTS = BASE + 'reader/ui/compose/ComposeReaderPageComponents.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r55: ' + message)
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
        die(f'{path}: anchor found {found}x, expected {count}x: {old[:120]!r}')
    write(path, text.replace(old, new))


def need(path, needle):
    if needle not in read(path):
        die(f'{path}: missing {needle[:120]!r}')


# ------------------------------------------------------------- ChaptersLoader
rep(LOADER, """            if (local.isNotEmpty() && !local.hasMissingLocalPages()) {
                local
            } else {
                org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                    "local chapter missing chapter=${chapter.id}, reading from the source",
                )
                loadRemoteChapter(chapter)
                    ?: throw java.io.IOException(
                        "This chapter's downloaded files are missing and it could not be loaded from its source",
                    )
            }""",
    """            val missing = local.isNotEmpty() && local.hasMissingLocalPages()
            val offline = networkState.isOfflineOrRestricted()
            org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                "open chapter=${chapter.id} localPages=${local.size} missing=$missing offline=$offline",
            )
            if (local.isNotEmpty() && (!missing || offline)) {
                // Offline the downloaded copy on disk is the chapter: reading it needs
                // no network, and its pages are the ones the stored translation was
                // made for. Handing it to the source fallback offline only swaps the
                // translated download for a remembered list of original pages.
                local
            } else {
                org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                    "local chapter missing chapter=${chapter.id}, reading from the source",
                )
                loadRemoteChapter(chapter)
                    ?: local.takeIf { it.isNotEmpty() }
                    ?: throw java.io.IOException(
                        "This chapter's downloaded files are missing and it could not be loaded from its source",
                    )
            }""")

# ------------------------------------------------------------- TranslateArchive
rep(ARCHIVE, """    private val entryCache = ConcurrentHashMap<Long, Set<String>>()""",
    """    private val entryCache = ConcurrentHashMap<Long, Set<String>>()

    /** A chapter's page ids in reading order, read from its archive once. */
    private val orderCache = ConcurrentHashMap<Long, List<Long>>()""")

# A repacked or deleted chapter must not keep serving its old page order.
rep(ARCHIVE, """    private fun pruneChapter(chapterId: Long) {
        entryCache.remove(chapterId)""",
    """    private fun pruneChapter(chapterId: Long) {
        entryCache.remove(chapterId)
        orderCache.remove(chapterId)""")
rep(ARCHIVE, """        saveKeys()
        entryCache.remove(chapterId)
        staged.deleteRecursively()""",
    """        saveKeys()
        entryCache.remove(chapterId)
        orderCache.remove(chapterId)
        staged.deleteRecursively()""")
rep(ARCHIVE, """        index.clear()
        keyIndex.clear()
        entryCache.clear()""",
    """        index.clear()
        keyIndex.clear()
        entryCache.clear()
        orderCache.clear()""")

rep(ARCHIVE, """    fun readBlocks(chapterId: Long, key: String): String? {""",
    """    /**
     * The chapter's page ids in reading order, as packed into the archive, or null for
     * an archive packed before the order was stored. This is what lets a page opened
     * from the downloaded copy (local page id) find the translation stored under the
     * source's page id: same chapter, same index.
     */
    fun readOrder(chapterId: Long): List<Long>? {
        orderCache[chapterId]?.let { return it }
        val archive = archiveOf(chapterId) ?: return null
        if (!entries(chapterId).contains(ORDER_ENTRY)) return null
        val order = runCatching {
            ZipFile(archive).use { zip ->
                val entry = zip.getEntry(ORDER_ENTRY) ?: return null
                zip.getInputStream(entry).use { it.readBytes().toString(Charsets.UTF_8) }
            }.split(',').mapNotNull { it.trim().toLongOrNull() }
        }.getOrNull()?.takeIf { it.isNotEmpty() }
        if (order != null) orderCache[chapterId] = order
        return order
    }

    fun readBlocks(chapterId: Long, key: String): String? {""")

rep(ARCHIVE, """    fun finalizeChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
    ): File? {""",
    """    fun finalizeChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
        orderedPageIds: List<Long> = emptyList(),
    ): File? {""")

rep(ARCHIVE, """                zip.putNextEntry(ZipEntry(COMIC_INFO))
                zip.write(comicInfo(chapterId, chapterNo, chapterName, pictures.size).toByteArray(Charsets.UTF_8))
                zip.closeEntry()""",
    """                zip.putNextEntry(ZipEntry(COMIC_INFO))
                zip.write(comicInfo(chapterId, chapterNo, chapterName, pictures.size).toByteArray(Charsets.UTF_8))
                zip.closeEntry()
                // The page order, so a page opened from the downloaded copy can find
                // its translation by chapter + index whatever id form it carries.
                val order = orderedPageIds.ifEmpty {
                    File(staged, ORDER_ENTRY).takeIf { it.isFile }
                        ?.readText()?.split(',')?.mapNotNull { it.trim().toLongOrNull() }
                        .orEmpty()
                }
                if (order.isNotEmpty()) {
                    zip.putNextEntry(ZipEntry(ORDER_ENTRY))
                    zip.write(order.joinToString(",").toByteArray(Charsets.UTF_8))
                    zip.closeEntry()
                }""")

rep(ARCHIVE, """        const val COMIC_INFO = "ComicInfo.xml\"""",
    """        const val COMIC_INFO = "ComicInfo.xml"
        const val ORDER_ENTRY = ".pages.txt\"""")

# ------------------------------------------------------------- TranslateCache
rep(CACHE, """    fun manifest(chapterId: Long): List<Long>? {""",
    """    /**
     * Remembers a chapter's page ids in reading order, beside its manifest. Unlike the
     * manifest this survives packing: it is how a page opened from the downloaded copy
     * (local page id) finds the translation stored under the source's page id, by
     * chapter + index, with no network.
     */
    fun writeOrder(chapterId: Long, pageIds: List<Long>) {
        if (pageIds.isEmpty()) return
        // Never replace an order that resolves to stored translations with one that
        // does not: opening the downloaded copy offline must not overwrite the
        // source page order with local ids that have no translation stored.
        val existing = readOrderFile(chapterId)
        if (existing != null && existing != pageIds) {
            val existingHits = existing.count { storedHit(it) }
            val newHits = pageIds.count { storedHit(it) }
            if (existingHits > newHits) return
        }
        pinnedRoot.mkdirs()
        runCatching {
            File(pinnedRoot, "order-$chapterId.txt").writeText(pageIds.joinToString(","))
        }
    }

    /** Whether a translation is stored for this page id, without a stat per page. */
    private fun storedHit(pageId: Long): Boolean {
        val known = storeNames()
        return booleanArrayOf(false, true).any { overlay ->
            val key = key(pageId, overlay, "fast")
            archive.chapterOfKey(key) != null || "$key.jpg" in known
        }
    }

    private fun readOrderFile(chapterId: Long): List<Long>? {
        val file = File(pinnedRoot, "order-$chapterId.txt")
        if (!file.isFile) return null
        return runCatching {
            file.readText().split(',').mapNotNull { it.trim().toLongOrNull() }
        }.getOrNull()?.takeIf { it.isNotEmpty() }
    }

    /**
     * The stored key of the [index]-th page of a chapter, whatever id form the reader
     * is holding. Order comes from the order file, the archive's own page list, the
     * manifest, or -- for chapters packed before any of those -- a remembered page
     * list whose ids hash to exactly the keys this chapter's archive holds.
     */
    fun keyAt(chapterId: Long, index: Int): String? {
        if (index < 0) return null
        val orders = listOfNotNull(
            readOrderFile(chapterId),
            archive.readOrder(chapterId),
            manifest(chapterId),
        )
        for (order in orders) {
            val pageId = order.getOrNull(index) ?: continue
            findKey(pageId)?.let { return it }
        }
        val recovered = recoverOrder(chapterId) ?: return null
        val pageId = recovered.getOrNull(index) ?: return null
        return findKey(pageId)
    }

    private fun recoverOrder(chapterId: Long): List<Long>? {
        val archived = archive.storedKeys(chapterId)
        if (archived.isEmpty()) return null
        val dir = File(appContext.filesDir, "chapter-pages")
        val candidates = dir.listFiles()?.filter { it.isFile && it.name.endsWith(".txt") }
            .orEmpty()
        var best: List<Long>? = null
        var bestHits = 0
        for (file in candidates) {
            val ids = runCatching {
                file.readLines().mapNotNull { it.split('\\t').firstOrNull()?.toLongOrNull() }
            }.getOrNull().orEmpty()
            if (ids.isEmpty()) continue
            val hits = ids.count { pageId ->
                key(pageId, false, "fast") in archived || key(pageId, true, "fast") in archived
            }
            // The chapter's own list: nearly every page is in the archive (a no-text
            // page may be absent), and no other chapter's list can match like that.
            if (hits > bestHits && hits >= ids.size - 2 && hits * 2 >= archived.size) {
                best = ids
                bestHits = hits
            }
        }
        if (best != null) writeOrder(chapterId, best)
        return best
    }

    fun manifest(chapterId: Long): List<Long>? {""")

rep(CACHE, """        File(pinnedRoot, "pages-$chapterId.txt").delete()
        File(pinnedRoot, "chapter-$chapterId.done").delete()
        if (archive.deleteChapter(chapterId)) removed++""",
    """        File(pinnedRoot, "pages-$chapterId.txt").delete()
        File(pinnedRoot, "order-$chapterId.txt").delete()
        File(pinnedRoot, "chapter-$chapterId.done").delete()
        if (archive.deleteChapter(chapterId)) removed++""")

rep(CACHE, """        val written = archive.finalizeChapter(mangaTitle, chapterId, chapterNo, chapterName) != null""",
    """        val written = archive.finalizeChapter(
            mangaTitle, chapterId, chapterNo, chapterName, orderedPageIds = pages,
        ) != null""")

# ------------------------------------------------------------- TranslateRunner
rep(RUNNER, """    /** The translated page if it is already on the disk, without any network. */
    fun hydrate(context: Context, pageId: Long): TranslateState {""",
    """    /**
     * The translated page if it is already on the disk, without any network. When the
     * page id form differs from the one the translation was stored under (a downloaded
     * chapter opened offline carries local page ids), [chapterId] + [index] find the
     * same page's translation in its chapter archive.
     */
    fun hydrate(
        context: Context,
        pageId: Long,
        chapterId: Long = 0L,
        index: Int = -1,
    ): TranslateState {""")

rep(RUNNER, """        val hit = store.read(fastKey)?.takeUnless {
            !store.isArchivedKey(fastKey) &&
                (TranslateTextCleanup.isStale(it.first) || !store.isTranslationCurrent(fastKey))
        } ?: return current
        val done = TranslateState.Done(hit.first, hit.second)
        TranslateStore.set(pageId, done)
        TranslateStore.record("cache hit page=$pageId fast")
        return done
    }""",
    """        val hit = store.read(fastKey)?.takeUnless {
            !store.isArchivedKey(fastKey) &&
                (TranslateTextCleanup.isStale(it.first) || !store.isTranslationCurrent(fastKey))
        }
        if (hit != null) {
            val done = TranslateState.Done(hit.first, hit.second)
            TranslateStore.set(pageId, done)
            TranslateStore.record("cache hit page=$pageId fast")
            return done
        }
        if (chapterId != 0L && index >= 0) {
            val key = store.keyAt(chapterId, index)
            val archived = key?.let { store.read(it) }
            if (archived != null) {
                val done = TranslateState.Done(archived.first, archived.second)
                TranslateStore.set(pageId, done)
                TranslateStore.record(
                    "cache hit chapter=$chapterId index=$index page=$pageId by-order",
                )
                return done
            }
            TranslateStore.record(
                "cache miss chapter=$chapterId index=$index page=$pageId key=${key != null}",
            )
        }
        return current
    }""")

rep(RUNNER, """    fun translatedUri(context: Context, pageId: Long): Uri? {
        if (autoPaused || !TranslateSettings.isEnabled(context)) return null
        val done = hydrate(context, pageId) as? TranslateState.Done ?: return null""",
    """    fun translatedUri(
        context: Context,
        pageId: Long,
        chapterId: Long = 0L,
        index: Int = -1,
    ): Uri? {
        if (autoPaused || !TranslateSettings.isEnabled(context)) return null
        val done = hydrate(context, pageId, chapterId, index) as? TranslateState.Done
            ?: return null""")

rep(RUNNER, """    fun submit(context: Context, loader: PageLoader, page: ContentPage, force: Boolean = false) {
        this.loader = loader
        if (!TranslateSettings.isEnabled(context)) return
        if (autoPaused && !force) return""",
    """    fun submit(context: Context, loader: PageLoader, page: ContentPage, force: Boolean = false) {
        this.loader = loader
        if (!TranslateSettings.isEnabled(context)) return
        if (autoPaused && !force) return
        if (!force && !isOnline(context)) {
            // Offline there is nothing to translate with: show what is on disk and
            // leave the state alone, instead of a doomed run ending in failure over
            // a page whose translation may already be stored.
            hydrate(context, page.id)
            return
        }""")

# Remember the page order wherever a chapter manifest is written.
rep(RUNNER, """        store.writeManifest(chapterId, pageIds)""",
    """        store.writeManifest(chapterId, pageIds)
        store.writeOrder(chapterId, pageIds)""")
rep(RUNNER, """            chapterStore.writeManifest(chapterId, pages.map { it.id })""",
    """            chapterStore.writeManifest(chapterId, pages.map { it.id })
            chapterStore.writeOrder(chapterId, pages.map { it.id })""")
rep(RUNNER, """        cache(context).writeManifest(chapterId, pages.map { it.id })""",
    """        cache(context).writeManifest(chapterId, pages.map { it.id })
        cache(context).writeOrder(chapterId, pages.map { it.id })""")
rep(RUNNER, """        cache(context).writeManifest(chapterId, chapterPages.map { it.id })""",
    """        cache(context).writeManifest(chapterId, chapterPages.map { it.id })
        cache(context).writeOrder(chapterId, chapterPages.map { it.id })""")
rep(RUNNER, """            store.writeManifest(chapterId, chapterPages.map { it.id })""",
    """            store.writeManifest(chapterId, chapterPages.map { it.id })
            store.writeOrder(chapterId, chapterPages.map { it.id })""")

# ------------------------------------------------------------- reader wiring
rep(VM, """    /** Show a page that is already translated on disk without any network. */
    fun hydrate(page: ContentPage) {
        TranslateRunner.hydrate(context, page.id)
    }""",
    """    /** Show a page that is already translated on disk without any network. */
    fun hydrate(page: ContentPage, chapterId: Long = 0L, index: Int = -1) {
        TranslateRunner.hydrate(context, page.id, chapterId, index)
    }""")

rep(COMPONENTS, """            translateViewModel.hydrate(contentPage)""",
    """            translateViewModel.hydrate(contentPage, page.chapterId, page.index)""")

rep(PIPELINE, """                .translatedUri(context, page.id)""",
    """                .translatedUri(context, page.id, page.chapterId, page.index)""")

# ------------------------------------------------------------------ version
rep(GRADLE, 'versionCode = 1340', 'versionCode = 1341')

need(LOADER, 'offline=$offline')
need(CACHE, 'fun keyAt')
need(CACHE, 'fun writeOrder')
need(ARCHIVE, 'val orderCache')
need(ARCHIVE, 'fun readOrder')
need(ARCHIVE, 'ORDER_ENTRY')
need(RUNNER, 'by-order')
need(VM, 'chapterId: Long = 0L')
need(PIPELINE, 'page.chapterId, page.index')
need(GRADLE, 'versionCode = 1341')
print('r55 applied')
