#!/usr/bin/env python3
"""KoTo Lite r41: the CBZ is the chapter, and nothing loose is left behind.

r40 packed a finished chapter into one CBZ under Translated/<manga>/ but deliberately kept the
loose originals, and the scratch cache of pages translated while reading still lived in the
folder he picked, as hundreds of hash-named .jpg/.json pairs. He asked for the download layout:
one archive per chapter, one folder per manhwa, nothing else to look at.

So now, once an archive has been written and read back with every page's picture and blocks
inside it, the loose copies, the page list and the chapter marker are deleted. Chapters r40
already packed are cleaned up the same way, in the background and again from the details
screen. A chapter packs as soon as its queue run finishes instead of waiting for the next
visit to its details screen. And the scratch cache moves into the app's own folder, with the
loose pages already in his folder moved across, so the folder he picked only ever holds
Translated/<manga>/<chapter>.cbz.
"""
import re
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
CACHE = PKG + '/TranslateCache.kt'
ARCHIVE = PKG + '/TranslateArchive.kt'
RUNNER = PKG + '/TranslateRunner.kt'
STATUS = PKG + '/ChapterTranslationStatus.kt'
VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r41: ' + message)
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


# r40 has to be in place: this script only finishes what it started.
need(ARCHIVE, 'class TranslateArchive(context: Context)')
need(CACHE, 'fun packChapter(')
need(CACHE, 'fun needsPacking(chapterId: Long)')
need(VM, 'packFinishedChapters(chapterIds)')

# ---------------------------------------------------------------- the scratch cache moves out

rep(
    CACHE,
    """    /** Translations of downloaded chapters live here and are never evicted. */
    private val pinnedRoot: File
        get() = File(root, "pinned")
""",
    """    /** Translations of downloaded chapters live here and are never evicted. */
    private val pinnedRoot: File
        get() = File(root, "pinned")

    /**
     * Pages translated while reading are a cache, not a download: they live in the app's own
     * folder, so the folder he picked only ever holds finished chapters, one CBZ each under
     * Translated/<manga>/, instead of hundreds of hash-named page files.
     */
    private val scratchRoot: File
        get() = File(appContext.filesDir, "manga-translate-cache")
""",
)

# A layout bump wipes the scratch cache only. What is in his folder is his.
rep(
    CACHE,
    """        val marker = File(root, ".version")
        val stored = runCatching { marker.readText().trim().toInt() }.getOrNull()
        if (stored != VERSION) {
            // Keep the pinned folder: chapters the user translated for offline reading are his.
            root.listFiles()?.forEach { file ->
                if (file.name != pinnedRoot.name && file.name != ARCHIVE_DIR) file.deleteRecursively()
            }
            root.mkdirs()
            runCatching { marker.writeText(VERSION.toString()) }
        }
        if (!SWEPT.getAndSet(true)) {
            // Off the drawing path: a sweep must never stand between a tap and the first page.
            Thread { runCatching { sweep() } }.apply { isDaemon = true }.start()
        }
""",
    """        val marker = File(scratchRoot, ".version")
        val stored = runCatching { marker.readText().trim().toInt() }.getOrNull()
        if (stored != VERSION) {
            // Only the scratch cache goes stale. Finished chapters in the folder he picked are
            // his, and a layout bump never takes them.
            scratchRoot.deleteRecursively()
            scratchRoot.mkdirs()
            runCatching { marker.writeText(VERSION.toString()) }
        }
        if (!SWEPT.getAndSet(true)) {
            // Off the drawing path: moving the old loose pages and dropping the originals r40
            // kept must never stand between a tap and the first page.
            Thread {
                runCatching { migrateScratch() }
                runCatching { cleanupArchivedLoose() }
                runCatching { sweep() }
            }.apply { isDaemon = true }.start()
        }
""",
)

rep(
    CACHE,
    """    fun read(key: String): Pair<List<TranslateBlock>, Uri>? =
        readFromArchive(key) ?: readFrom(pinnedRoot, key) ?: readFrom(root, key)
""",
    """    fun read(key: String): Pair<List<TranslateBlock>, Uri>? =
        readFromArchive(key) ?: readFrom(pinnedRoot, key) ?: readFrom(scratchRoot, key)

    /** Whether this page is already inside a finished chapter's archive. */
    fun isArchivedKey(key: String): Boolean = archive.chapterOfKey(key) != null
""",
)

# A page that is already archived is never written back out as a loose pinned file.
rep(
    CACHE,
    """        val dir = if (pinned) pinnedRoot else root
""",
    """        val dir = if (pinned && archive.chapterOfKey(key) == null) pinnedRoot else scratchRoot
""",
)
rep(
    CACHE,
    """        if (!pinned) trim()
""",
    """        if (dir == scratchRoot) trim()
""",
)

rep(
    CACHE,
    """    fun promote(key: String) {
        forgetNames()
        val source = File(root, "$key.jpg")
""",
    """    fun promote(key: String) {
        // Already packed: promoting it again would only recreate the loose files r41 removed.
        if (archive.chapterOfKey(key) != null) return
        forgetNames()
        val source = File(scratchRoot, "$key.jpg")
""",
)
rep(
    CACHE,
    """            val sourceJson = File(root, "$key.json")
""",
    """            val sourceJson = File(scratchRoot, "$key.json")
""",
)

rep(
    CACHE,
    """        root.list()?.let { collected.addAll(it) }
""",
    """        scratchRoot.list()?.let { collected.addAll(it) }
""",
)

rep(
    CACHE,
    """            if (File(root, "$key.jpg").isFile || File(pinnedRoot, "$key.jpg").isFile) return key
""",
    """            if (archive.chapterOfKey(key) != null ||
                File(scratchRoot, "$key.jpg").isFile ||
                File(pinnedRoot, "$key.jpg").isFile
            ) {
                return key
            }
""",
)

# An archived chapter needs no page list and no marker: the archive is both.
rep(
    CACHE,
    """    fun writeManifest(chapterId: Long, pageIds: List<Long>) {
        pinnedRoot.mkdirs()
""",
    """    fun writeManifest(chapterId: Long, pageIds: List<Long>) {
        if (archive.isArchived(chapterId)) return
        pinnedRoot.mkdirs()
""",
)
rep(
    CACHE,
    """    fun markChapterDone(chapterId: Long, pages: Int) {
        forgetNames()
        pinnedRoot.mkdirs()
""",
    """    fun markChapterDone(chapterId: Long, pages: Int) {
        if (archive.isArchived(chapterId)) return
        forgetNames()
        pinnedRoot.mkdirs()
""",
)

rep(
    CACHE,
    """        runCatching { File(root, noTextName(pageId)).writeText("1") }
""",
    """        scratchRoot.mkdirs()
        runCatching { File(scratchRoot, noTextName(pageId)).writeText("1") }
""",
)
rep(
    CACHE,
    """    fun hasNoText(pageId: Long): Boolean = File(root, noTextName(pageId)).isFile
""",
    """    fun hasNoText(pageId: Long): Boolean = File(scratchRoot, noTextName(pageId)).isFile
""",
)

rep(
    CACHE,
    """    fun sizeBytes(): Long = sizeOf(root)
""",
    """    fun sizeBytes(): Long = sizeOf(scratchRoot)
""",
)

# Clearing takes the known translation folders, never whatever else sits in the folder he
# picked: that folder can be a downloads folder with chapters of its own in it.
rep(
    CACHE,
    """    fun clear() {
        root.deleteRecursively()
        root.mkdirs()
        runCatching { File(root, ".version").writeText(VERSION.toString()) }
    }
""",
    """    fun clear() {
        forgetNames()
        scratchRoot.deleteRecursively()
        pinnedRoot.deleteRecursively()
        File(root, ARCHIVE_DIR).deleteRecursively()
        archive.forgetAll()
        scratchRoot.mkdirs()
        runCatching { File(scratchRoot, ".version").writeText(VERSION.toString()) }
    }
""",
)

rep(
    ARCHIVE,
    """    fun deleteChapter(chapterId: Long): Boolean {
""",
    """    /** Forgets every archive in memory, for when the store itself has just been cleared. */
    fun forgetAll() {
        index.clear()
        keyIndex.clear()
        entryCache.clear()
        indexLoaded = false
        keysLoaded = false
    }

    fun deleteChapter(chapterId: Long): Boolean {
""",
)

# Relocating moves finished chapters. The scratch cache stays where it is, in the app.
rep(
    CACHE,
    """    fun relocateTo(target: File): Int {
        val from = root
        if (from.absolutePath == target.absolutePath) return 0
""",
    """    fun relocateTo(target: File): Int {
        val from = root
        if (from.absolutePath == target.absolutePath) return 0
        // Anything loose still sitting in the old folder is scratch: it goes to the app's own
        // folder, not across to the new one.
        migrateScratch()
""",
)
rep(
    CACHE,
    """        copyDir(from, target)
        runCatching { File(target, ".version").writeText(VERSION.toString()) }
        return moved
""",
    """        copyDir(from, target)
        forgetNames()
        return moved
""",
)

rep(
    CACHE,
    """        val files = root.listFiles()?.filter { it.isFile && !it.name.startsWith(".") } ?: return
""",
    """        val files = scratchRoot.listFiles()?.filter { it.isFile && !it.name.startsWith(".") } ?: return
""",
)

# Both folders a loose page can be in, for delete() and sweep().
rep(
    CACHE,
    """        for (dir in arrayOf(root, pinnedRoot)) {
            File(dir, "$key.jpg").delete()
""",
    """        for (dir in arrayOf(scratchRoot, pinnedRoot)) {
            File(dir, "$key.jpg").delete()
""",
)
rep(
    CACHE,
    """        for (dir in arrayOf(root, pinnedRoot)) {
            val files = dir.listFiles() ?: continue
""",
    """        for (dir in arrayOf(scratchRoot, pinnedRoot)) {
            val files = dir.listFiles() ?: continue
""",
)

# The drawing check reads the blocks from wherever the page actually is, archive included:
# without this a packed chapter looked stale, was translated again, and came back loose.
rep(
    CACHE,
    """    fun isRenderCurrent(key: String): Boolean {
        val json = File(if (isPinned(key)) pinnedRoot else root, "$key.json")
        if (!json.isFile) return false
        return runCatching {
            val data = JSONObject(json.readText())
""",
    """    fun isRenderCurrent(key: String): Boolean {
        val chapterId = archive.chapterOfKey(key)
        val text = if (chapterId != null) {
            archive.readBlocks(chapterId, key)
        } else {
            File(if (isPinned(key)) pinnedRoot else scratchRoot, "$key.json")
                .takeIf { it.isFile }
                ?.let { runCatching { it.readText() }.getOrNull() }
        } ?: return false
        return runCatching {
            val data = JSONObject(text)
""",
)

# Clearing a packed chapter: it has no page list left, so its archive names the pages and
# the scratch copies go with it, or the chapter quietly comes back from the cache.
rep(
    CACHE,
    """    fun clearChapter(chapterId: Long): Int {
        forgetNames()
        val pages = manifest(chapterId).orEmpty()
        var removed = 0
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, "fast")
                if (File(pinnedRoot, "$key.jpg").isFile || File(root, "$key.jpg").isFile) removed++
                delete(key)
            }
            File(root, noTextName(pageId)).delete()
        }
""",
    """    fun clearChapter(chapterId: Long): Int {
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
        }
        for (key in archive.storedKeys(chapterId)) {
            if ((File(pinnedRoot, "$key.jpg").isFile || File(scratchRoot, "$key.jpg").isFile) &&
                counted.add(key)
            ) {
                removed++
            }
            delete(key)
        }
""",
)

# ------------------------------------------------- packing now removes the loose originals

rep(
    CACHE,
    """    /** Whether a finished chapter is still stored as loose files instead of its one archive. */
    fun needsPacking(chapterId: Long): Boolean =
        !archive.isArchived(chapterId) && File(pinnedRoot, "chapter-$chapterId.done").isFile
""",
    """    /**
     * Whether a finished chapter still has loose files to pack or to drop: not packed yet, or
     * packed by r40, which kept the originals beside the archive.
     */
    fun needsPacking(chapterId: Long): Boolean =
        File(pinnedRoot, "chapter-$chapterId.done").isFile ||
            (archive.isArchived(chapterId) && File(pinnedRoot, "pages-$chapterId.txt").isFile)
""",
)

rep(
    CACHE,
    """        if (archive.isArchived(chapterId)) return true
        val pages = manifest(chapterId).orEmpty()
        if (pages.isEmpty()) return false
        var staged = 0
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, FAST_ENGINE)
                val picture = File(pinnedRoot, "$key.jpg")
                if (!picture.isFile) continue
                if (archive.stagePage(chapterId, key, picture, File(pinnedRoot, "$key.json"))) staged++
            }
        }
        if (staged == 0) return false
        val written = archive.finalizeChapter(mangaTitle, chapterId, chapterNo, chapterName) != null
        if (!written) return false
        // The loose copies, the page list and the marker stay: this build writes the archive and
        // reads it back, and only a later, visible step deletes anything. A chapter he translated
        // himself is never at the mercy of a pack that goes wrong.
        forgetNames()
        return true
    }
""",
    """        val pages = manifest(chapterId).orEmpty()
        if (archive.isArchived(chapterId)) {
            // Packed by r40, which kept the originals. The archive has been read since, so the
            // loose copies it provably holds can go now.
            return cleanupArchivedChapter(chapterId, pages)
        }
        if (pages.isEmpty()) return false
        var staged = 0
        for (pageId in pages) {
            for (overlay in booleanArrayOf(false, true)) {
                val key = key(pageId, overlay, FAST_ENGINE)
                val picture = File(pinnedRoot, "$key.jpg")
                if (!picture.isFile) continue
                if (archive.stagePage(chapterId, key, picture, File(pinnedRoot, "$key.json"))) staged++
            }
        }
        if (staged == 0) return false
        val written = archive.finalizeChapter(mangaTitle, chapterId, chapterNo, chapterName) != null
        if (!written) return false
        // finalizeChapter read the archive back before returning. Only now, with the chapter
        // provably inside its one CBZ, do the loose copies go: the CBZ is the chapter.
        return cleanupArchivedChapter(chapterId, pages)
    }

    /**
     * Drops the loose copies of a chapter whose archive is already written. A loose page is
     * removed only when the archive holds both its picture and its blocks, and the page list
     * and marker go only when no pinned page of the chapter is left outside the archive, so a
     * pack that went wrong can never take a chapter with it.
     */
    private fun cleanupArchivedChapter(chapterId: Long, pages: List<Long>): Boolean {
        val entries = archive.entries(chapterId)
        if (entries.isEmpty()) return false
        val removable = archive.storedKeys(chapterId).filter { entries.contains("$it.json") }
        if (removable.isEmpty()) return false
        for (key in removable) {
            File(pinnedRoot, "$key.jpg").delete()
            File(pinnedRoot, "$key.json").delete()
        }
        val leftOutside = pages.any { pageId ->
            booleanArrayOf(false, true).any { overlay ->
                val key = key(pageId, overlay, FAST_ENGINE)
                key !in removable && File(pinnedRoot, "$key.jpg").isFile
            }
        }
        if (!leftOutside) {
            File(pinnedRoot, "pages-$chapterId.txt").delete()
            File(pinnedRoot, "chapter-$chapterId.done").delete()
        }
        forgetNames()
        return true
    }

    /** Every chapter r40 packed while keeping its originals, cleaned up in one pass. */
    private fun cleanupArchivedLoose() {
        val files = pinnedRoot.listFiles() ?: return
        for (file in files) {
            val chapterId = when {
                file.name.startsWith("pages-") && file.name.endsWith(".txt") ->
                    file.name.removePrefix("pages-").removeSuffix(".txt").toLongOrNull()
                file.name.startsWith("chapter-") && file.name.endsWith(".done") ->
                    file.name.removePrefix("chapter-").removeSuffix(".done").toLongOrNull()
                else -> null
            } ?: continue
            if (!archive.isArchived(chapterId)) continue
            cleanupArchivedChapter(chapterId, manifest(chapterId).orEmpty())
        }
    }

    /**
     * Moves the loose scratch pages out of the folder he picked and into the app's own folder.
     * Only the store's own files move: a hash-named page pair, a no-text mark, a half-written
     * part. Anything else in that folder is not ours and is left exactly where it is.
     */
    private fun migrateScratch() {
        val from = root
        if (from.absolutePath == scratchRoot.absolutePath) return
        val files = from.listFiles() ?: return
        var changed = false
        for (file in files) {
            if (!file.isFile) continue
            val name = file.name
            if (name == ".version") {
                file.delete()
                continue
            }
            val stem = name.substringBefore('.')
            val isPage = stem.length == 64 &&
                stem.all { it in '0'..'9' || it in 'a'..'f' } &&
                (name.endsWith(".jpg") || name.endsWith(".json") || name.endsWith(".part"))
            if (!isPage && !name.startsWith(".notext-")) continue
            if (name.endsWith(".part")) {
                file.delete()
                changed = true
                continue
            }
            scratchRoot.mkdirs()
            val target = File(scratchRoot, name)
            val moved = if (target.isFile) {
                file.delete()
            } else {
                file.renameTo(target) || runCatching {
                    file.copyTo(target, overwrite = false)
                    file.delete()
                    true
                }.getOrDefault(false)
            }
            if (moved) changed = true
        }
        if (changed) forgetNames()
    }
""",
)

# A page read translated may only be in the scratch cache when its chapter is packed: stage
# it from wherever it is, so the archive is never short a page the phone already has.
rep(
    CACHE,
    """                val key = key(pageId, overlay, FAST_ENGINE)
                val picture = File(pinnedRoot, "$key.jpg")
                if (!picture.isFile) continue
                if (archive.stagePage(chapterId, key, picture, File(pinnedRoot, "$key.json"))) staged++
""",
    """                val key = key(pageId, overlay, FAST_ENGINE)
                val dir = if (File(pinnedRoot, "$key.jpg").isFile) pinnedRoot else scratchRoot
                val picture = File(dir, "$key.jpg")
                if (!picture.isFile) continue
                if (archive.stagePage(chapterId, key, picture, File(dir, "$key.json"))) staged++
""",
)

rep(
    CACHE,
    """    fun stagePinned(chapterId: Long, key: String): Boolean {
        val picture = File(root, "$key.jpg")
        if (!picture.isFile) return false
        return archive.stagePage(chapterId, key, picture, File(root, "$key.json"))
    }
""",
    """    fun stagePinned(chapterId: Long, key: String): Boolean {
        val picture = File(scratchRoot, "$key.jpg")
        if (!picture.isFile) return false
        return archive.stagePage(chapterId, key, picture, File(scratchRoot, "$key.json"))
    }
""",
)

# The packChapter comment said the loose copies are dropped; now they really are, after the
# archive is verified. Say so where the next reader will look.
rep(
    CACHE,
    """     * Packs a finished chapter's loose files into its one archive and then drops the loose copies.
     * The archive is written and renamed into place before anything is deleted, so a chapter is
     * never lost to a half written file. This is also the migration of the old layout.
""",
    """     * Packs a finished chapter's loose files into its one archive and then drops the loose copies.
     * The archive is written, renamed into place and read back before anything is deleted, so a
     * chapter is never lost to a half written file. This is also the migration of the old layout,
     * including the chapters r40 packed while keeping their originals.
""",
)

# ------------------------------------------------------- a chapter packs when it finishes

rep(
    RUNNER,
    """    data class ChapterBatch(val chapterId: Long, val pages: List<ContentPage>)
""",
    """    data class ChapterBatch(
        val chapterId: Long,
        val pages: List<ContentPage>,
        val mangaTitle: String? = null,
        val chapterNo: String? = null,
        val chapterName: String? = null,
    )
""",
)

rep(
    RUNNER,
    """        queueBase: Int = 0,
        queueTotal: Int = 0,
    ) {
""",
    """        queueBase: Int = 0,
        queueTotal: Int = 0,
        mangaTitle: String? = null,
        chapterNo: String? = null,
        chapterName: String? = null,
    ) {
""",
)

# Already translated, nothing to run: pack it now instead of leaving loose files behind.
rep(
    RUNNER,
    """            pages.forEach { chapterStore.promote(chapterStore.key(it.id, overlayFlag, FAST_TAG)) }
            chapterStore.writeManifest(chapterId, pages.map { it.id })
            chapterStore.markChapterDone(chapterId, pages.size)
""",
    """            pages.forEach { chapterStore.promote(chapterStore.key(it.id, overlayFlag, FAST_TAG)) }
            chapterStore.writeManifest(chapterId, pages.map { it.id })
            chapterStore.markChapterDone(chapterId, pages.size)
            if (!mangaTitle.isNullOrBlank()) {
                runCatching { chapterStore.packChapter(mangaTitle, chapterId, chapterNo, chapterName) }
            }
""",
)

# The queue run itself: pack in the same breath as marking the chapter done, while the
# foreground service is still up, so a finished chapter is one CBZ straight away.
rep(
    RUNNER,
    """            if (complete) {
                cache(context).markChapterDone(chapterId, pages.size)
            }
""",
    """            if (complete) {
                cache(context).markChapterDone(chapterId, pages.size)
                if (!mangaTitle.isNullOrBlank()) {
                    val packed = runCatching {
                        cache(context).packChapter(mangaTitle, chapterId, chapterNo, chapterName)
                    }.getOrDefault(false)
                    TranslateStore.record("packed chapter=$chapterId loose files removed=$packed")
                }
            }
""",
)

rep(
    RUNNER,
    """                            queueBase = queueBase,
                            queueTotal = queueTotal,
                        )
""",
    """                            queueBase = queueBase,
                            queueTotal = queueTotal,
                            mangaTitle = chapter.mangaTitle,
                            chapterNo = chapter.chapterNo,
                            chapterName = chapter.chapterName,
                        )
""",
)

# A packed chapter keeps the drawing it was packed with. Redrawing it for a font change
# would only recreate loose files; clearing and retranslating is how it gets a new one.
rep(
    RUNNER,
    """        if (store.isRenderCurrent(key)) return@withContext
""",
    """        if (store.isArchivedKey(key) || store.isRenderCurrent(key)) return@withContext
""",
)

# Reconciliation asks the archive too, not only the loose folders.
rep(
    STATUS,
    """                    val keys = cache.storedKeys(pages)
""",
    """                    val keys = cache.storedKeys(pages, chapterId)
""",
)

# The details screen hands the queue the names the archive file and folder are built from.
rep(
    VM,
    """                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner
                        .ChapterBatch(chapterId, pages)
""",
    """                    val chapter = details.allChapters.firstOrNull { it.id == chapterId }
                    org.skepsun.kototoro.reader.mangatranslate.TranslateRunner
                        .ChapterBatch(
                            chapterId,
                            pages,
                            details.toContent().title,
                            chapter?.number
                                ?.takeIf { it > 0f }
                                ?.let { value ->
                                    if (value % 1f == 0f) value.toInt().toString() else value.toString()
                                },
                            chapter?.title,
                        )
""",
)

rep(
    VM,
    """                            "packed chapter=$chapterId originals kept",
""",
    """                            "packed chapter=$chapterId loose files removed",
""",
)

need(CACHE, 'private val scratchRoot: File')
need(CACHE, 'fun migrateScratch()')
need(CACHE, 'fun cleanupArchivedLoose()')
need(RUNNER, 'mangaTitle = chapter.mangaTitle')

text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1326':
    die('versionCode is %s, expected 1326 from r40' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1327', 1))

print('r41: one CBZ per translated chapter, loose files removed, scratch cache in the app, versionCode 1327')
