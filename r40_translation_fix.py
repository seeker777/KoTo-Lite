#!/usr/bin/env python3
"""KoTo Lite r40: one CBZ per translated chapter.

The store kept every translated page as two loose files named by a SHA-256, plus a page list and a
marker per pinned chapter. That is unreadable in a file manager and awkward to back up. A finished
chapter is now one CBZ in a folder named after the manga, laid out like a downloaded chapter, while
the scratch cache of pages translated on the fly stays exactly as it was.
"""
import os
import re
import sys

ARCHIVE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateArchive.kt'
CACHE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateCache.kt'
VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
GRADLE = 'app/build.gradle'

ARCHIVE_SOURCE = r'''package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/**
 * One CBZ per translated chapter, in a folder named after the manga, laid out like a downloaded
 * chapter: `<translation root>/Translated/<manga title>/<chapter no>_<chapter name>.cbz`.
 *
 * A stored page keeps the name it already had in the old store: `<key>.jpg` is the rendered page and
 * `<key>.json` its blocks. Repacking the old store is therefore a move, not a rewrite: nothing is
 * re-hashed, re-OCR'd or re-rendered.
 *
 * The archive's entries are the chapter's page list, and the archive existing is the chapter's mark,
 * so a pinned chapter no longer needs its own `pages-<id>.txt` and `chapter-<id>.done` files.
 *
 * One index file at the store root maps a chapter id to its archive, so "is this chapter translated"
 * is a map lookup for every chapter on a screen instead of a stat per chapter.
 */
class TranslateArchive(context: Context) {

    private val appContext = context.applicationContext

    private val index = ConcurrentHashMap<Long, String>()

    @Volatile
    private var indexLoaded = false

    private val entryCache = ConcurrentHashMap<Long, Set<String>>()

    /** A stored page's name to the chapter that holds it, so a page lookup stays a map lookup. */
    private val keyIndex = ConcurrentHashMap<String, Long>()

    @Volatile
    private var keysLoaded = false

    /** Where archives live: beside the scratch cache, under the folder the user picked. */
    fun root(): File = File(TranslateSettings.storageRoot(appContext), TRANSLATED_DIR)

    fun mangaDir(mangaTitle: String): File = File(root(), safeName(mangaTitle))

    private fun loadIndex(): Map<Long, String> {
        if (indexLoaded) return index
        synchronized(this) {
            if (!indexLoaded) {
                val file = File(root(), INDEX_NAME)
                runCatching {
                    if (file.isFile) {
                        val json = JSONObject(file.readText())
                        for (key in json.keys()) {
                            val chapterId = key.toLongOrNull() ?: continue
                            val path = json.optString(key)
                            if (path.isNotEmpty()) index[chapterId] = path
                        }
                    }
                }
                indexLoaded = true
            }
        }
        return index
    }

    private fun saveIndex() {
        synchronized(this) {
            runCatching {
                val dir = root().apply { mkdirs() }
                val json = JSONObject()
                for ((chapterId, path) in loadIndex()) json.put(chapterId.toString(), path)
                File(dir, INDEX_NAME).writeText(json.toString())
            }
        }
    }

    fun count(): Int = loadIndex().size

    private fun loadKeys(): Map<String, Long> {
        if (keysLoaded) return keyIndex
        synchronized(this) {
            if (!keysLoaded) {
                val file = File(root(), KEYS_NAME)
                runCatching {
                    if (file.isFile) {
                        val json = JSONObject(file.readText())
                        for (key in json.keys()) {
                            val chapterId = json.optLong(key, 0L)
                            if (chapterId != 0L) keyIndex[key] = chapterId
                        }
                    }
                }
                keysLoaded = true
            }
        }
        return keyIndex
    }

    private fun saveKeys() {
        synchronized(this) {
            runCatching {
                val dir = root().apply { mkdirs() }
                val json = JSONObject()
                for ((key, chapterId) in loadKeys()) json.put(key, chapterId)
                File(dir, KEYS_NAME).writeText(json.toString())
            }
        }
    }

    /** The chapter that holds this stored page, or null when no archive has it. */
    fun chapterOfKey(key: String): Long? = loadKeys()[key]

    fun archiveOf(chapterId: Long): File? = loadIndex()[chapterId]?.let { File(root(), it) }

    fun isArchived(chapterId: Long): Boolean = archiveOf(chapterId)?.isFile == true

    /** The entry names of one chapter's archive, read once per chapter. */
    fun entries(chapterId: Long): Set<String> {
        entryCache[chapterId]?.let { return it }
        val archive = archiveOf(chapterId) ?: return emptySet()
        val names = runCatching {
            ZipFile(archive).use { zip -> zip.entries().asSequence().map { it.name }.toSet() }
        }.getOrDefault(emptySet())
        entryCache[chapterId] = names
        return names
    }

    /** The pages of a chapter that are stored in it. */
    fun storedKeys(chapterId: Long): Set<String> =
        entries(chapterId).asSequence().filter { it.endsWith(".jpg") }.map { it.substringBeforeLast('.') }.toSet()

    /**
     * One stored page, extracted next to the app so the renderer has a file to point at. The
     * extracted pages are kept for the chapter being read and dropped when it closes.
     */
    fun extractPage(chapterId: Long, key: String): File? {
        val archive = archiveOf(chapterId) ?: return null
        val target = File(File(File(appContext.cacheDir, EXTRACT_DIR), chapterId.toString()), "$key.jpg")
        if (target.isFile && target.length() > 0L) return target
        if (!entries(chapterId).contains("$key.jpg")) return null
        target.parentFile?.mkdirs()
        return runCatching {
            ZipFile(archive).use { zip ->
                val entry = zip.getEntry("$key.jpg") ?: return null
                zip.getInputStream(entry).use { input ->
                    target.outputStream().use { output -> input.copyTo(output) }
                }
            }
            target.takeIf { it.length() > 0L }
        }.getOrNull()
    }

    fun readBlocks(chapterId: Long, key: String): String? {
        val archive = archiveOf(chapterId) ?: return null
        if (!entries(chapterId).contains("$key.json")) return null
        return runCatching {
            ZipFile(archive).use { zip ->
                val entry = zip.getEntry("$key.json") ?: return null
                zip.getInputStream(entry).use { it.readBytes().toString(Charsets.UTF_8) }
            }
        }.getOrNull()
    }

    fun forgetChapter(chapterId: Long) {
        entryCache.remove(chapterId)
        File(File(appContext.cacheDir, EXTRACT_DIR), chapterId.toString()).deleteRecursively()
    }

    /** Drops every extracted page: called when the reader leaves the chapter. */
    fun dropExtracted() {
        File(appContext.cacheDir, EXTRACT_DIR).deleteRecursively()
    }

    /** Where a chapter is assembled before it becomes one file. */
    fun stageDir(chapterId: Long): File = File(File(appContext.cacheDir, STAGE_DIR), chapterId.toString())

    fun stagePage(chapterId: Long, key: String, jpg: File, json: File): Boolean = runCatching {
        val dir = stageDir(chapterId).apply { mkdirs() }
        if (json.isFile) json.copyTo(File(dir, "$key.json"), overwrite = true)
        jpg.copyTo(File(dir, "$key.jpg"), overwrite = true)
        true
    }.getOrDefault(false)

    fun stagedKeys(chapterId: Long): Set<String> =
        stageDir(chapterId).list()?.asSequence().orEmpty()
            .filter { it.endsWith(".jpg") }
            .map { it.substringBeforeLast('.') }
            .toSet()

    /**
     * Turns a chapter's staging folder into one archive. The archive is written under a temporary
     * name and renamed into place, so a killed job can never leave a half written CBZ that the
     * chapter list would count as finished.
     */
    fun finalizeChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
    ): File? {
        val staged = stageDir(chapterId)
        val pictures = staged.listFiles()?.filter { it.isFile && it.name.endsWith(".jpg") }.orEmpty()
        if (pictures.isEmpty()) return null
        val dir = mangaDir(mangaTitle).apply { mkdirs() }
        val name = uniqueName(dir, archiveName(chapterNo, chapterName))
        val target = File(dir, name)
        val temporary = File(dir, "$name.part")
        val written = runCatching {
            ZipOutputStream(temporary.outputStream().buffered()).use { zip ->
                zip.putNextEntry(ZipEntry(COMIC_INFO))
                zip.write(comicInfo(chapterId, chapterNo, chapterName, pictures.size).toByteArray(Charsets.UTF_8))
                zip.closeEntry()
                for (picture in pictures.sortedBy { it.name }) {
                    val key = picture.name.substringBeforeLast('.')
                    zip.putNextEntry(
                        ZipEntry("$key.jpg").apply {
                            // A JPEG is already compressed: storing it keeps the archive the same
                            // size as the loose files were and makes writing it much cheaper.
                            method = ZipEntry.STORED
                            size = picture.length()
                            compressedSize = picture.length()
                            crc = crcOf(picture)
                        },
                    )
                    picture.inputStream().use { it.copyTo(zip) }
                    zip.closeEntry()
                    val blocks = File(staged, "$key.json")
                    if (blocks.isFile) {
                        zip.putNextEntry(ZipEntry("$key.json"))
                        blocks.inputStream().use { it.copyTo(zip) }
                        zip.closeEntry()
                    }
                }
            }
            true
        }.getOrDefault(false)
        if (!written) {
            temporary.delete()
            return null
        }
        if (target.isFile) target.delete()
        if (!temporary.renameTo(target)) {
            temporary.delete()
            return null
        }
        // Read the archive back before anything is deleted anywhere: a chapter is never lost to a
        // file that was written but cannot be read.
        val verified = runCatching {
            ZipFile(target).use { zip ->
                val names = zip.entries().asSequence().map { it.name }.toSet()
                pictures.all { names.contains(it.name) }
            }
        }.getOrDefault(false)
        if (!verified) {
            target.delete()
            return null
        }
        val relative = File(safeName(mangaTitle), name).path
        index[chapterId] = relative
        saveIndex()
        for (picture in pictures) {
            keyIndex[picture.name.substringBeforeLast('.')] = chapterId
        }
        saveKeys()
        entryCache.remove(chapterId)
        staged.deleteRecursively()
        return target
    }

    fun deleteChapter(chapterId: Long): Boolean {
        val archive = archiveOf(chapterId)
        forgetChapter(chapterId)
        stageDir(chapterId).deleteRecursively()
        val deleted = archive?.delete() == true
        if (index.remove(chapterId) != null) saveIndex()
        if (keyIndex.values.removeAll { it == chapterId }) saveKeys()
        return deleted
    }

    fun sizeBytes(): Long = runCatching {
        root().walkTopDown().filter { it.isFile && !it.name.startsWith(".") }.sumOf { it.length() }
    }.getOrDefault(0L)

    private fun uniqueName(dir: File, name: String): String {
        if (!File(dir, name).isFile) return name
        val base = name.substringBeforeLast('.')
        var counter = 2
        while (File(dir, "$base ($counter).cbz").isFile) counter++
        return "$base ($counter).cbz"
    }

    private fun comicInfo(chapterId: Long, chapterNo: String?, chapterName: String?, pages: Int): String {
        fun escape(raw: String?) = (raw ?: "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        return buildString {
            append("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n")
            append("<ComicInfo>\n")
            append("  <Title>").append(escape(chapterName)).append("</Title>\n")
            append("  <Number>").append(escape(chapterNo)).append("</Number>\n")
            append("  <PageCount>").append(pages).append("</PageCount>\n")
            append("  <Notes>kotolite chapter ").append(chapterId).append("</Notes>\n")
            append("</ComicInfo>\n")
        }
    }

    private fun crcOf(file: File): Long {
        val crc = CRC32()
        file.inputStream().use { input ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val read = input.read(buffer)
                if (read <= 0) break
                crc.update(buffer, 0, read)
            }
        }
        return crc.value
    }

    private fun archiveName(chapterNo: String?, chapterName: String?): String {
        val number = safeName(chapterNo.orEmpty())
        val title = safeName(chapterName.orEmpty())
        val base = when {
            number.isNotEmpty() && title.isNotEmpty() -> number + "_" + title
            number.isNotEmpty() -> number
            title.isNotEmpty() -> title
            else -> "chapter"
        }
        return "$base$ARCHIVE_SUFFIX"
    }

    /** A name a file manager and a backup tool both accept. */
    fun safeName(raw: String): String = raw
        .replace(Regex("[\\\\/:*?\"<>|\\p{Cntrl}]"), "_")
        .replace(Regex("\\s+"), " ")
        .trim()
        .trimEnd('.')
        .take(MAX_NAME)

    private companion object {
        const val TRANSLATED_DIR = "Translated"
        const val INDEX_NAME = ".index.json"
        const val KEYS_NAME = ".keys.json"
        const val ARCHIVE_SUFFIX = ".cbz"
        const val COMIC_INFO = "ComicInfo.xml"
        const val STAGE_DIR = "translate-staging"
        const val EXTRACT_DIR = "translate-extract"
        const val MAX_NAME = 96
    }
}
'''


def die(message):
    print('r40: ' + message)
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


if os.path.exists(ARCHIVE):
    die('%s already exists' % ARCHIVE)
write(ARCHIVE, ARCHIVE_SOURCE)

# the store knows about archives without losing the scratch cache
rep(
    CACHE,
    """class TranslateCache(context: Context) {

    private val appContext = context.applicationContext
""",
    """class TranslateCache(context: Context) {

    private val appContext = context.applicationContext

    /** Finished chapters live in one archive each, beside the scratch pages. */
    private val archive by lazy { TranslateArchive(appContext) }
""",
)

rep(
    CACHE,
    """    fun read(key: String): Pair<List<TranslateBlock>, Uri>? =
        readFrom(pinnedRoot, key) ?: readFrom(root, key)
""",
    """    fun read(key: String): Pair<List<TranslateBlock>, Uri>? =
        readFromArchive(key) ?: readFrom(pinnedRoot, key) ?: readFrom(root, key)

    /** A page whose chapter was finished: extract it from the chapter's archive. */
    private fun readFromArchive(key: String): Pair<List<TranslateBlock>, Uri>? {
        val chapterId = archive.chapterOfKey(key) ?: return null
        val picture = archive.extractPage(chapterId, key) ?: return null
        val blocks = archive.readBlocks(chapterId, key)?.let(::decode) ?: return null
        return blocks to Uri.fromFile(picture)
    }
""",
)

rep(
    CACHE,
    """    fun isPinned(key: String): Boolean = File(pinnedRoot, "$key.jpg").isFile && File(pinnedRoot, "$key.json").isFile
""",
    """    fun isPinned(key: String): Boolean =
        (File(pinnedRoot, "$key.jpg").isFile && File(pinnedRoot, "$key.json").isFile) ||
            archive.chapterOfKey(key) != null
""",
)

rep(
    CACHE,
    """    fun storedKeys(pageIds: List<Long>): List<String?> {
        val known = storeNames()
""",
    """    fun storedKeys(pageIds: List<Long>, chapterId: Long? = null): List<String?> {
        val archived = chapterId?.let { archive.storedKeys(it) }.orEmpty()
        val known = storeNames()
""",
)

rep(
    CACHE,
    """            when {
                known.contains("$plain.jpg") -> plain
""",
    """            when {
                archived.contains(plain) -> plain
                archived.contains(overlay) -> overlay
                known.contains("$plain.jpg") -> plain
""",
)

rep(
    CACHE,
    """    fun hasManifest(chapterId: Long): Boolean = File(pinnedRoot, "pages-$chapterId.txt").isFile
""",
    """    fun hasManifest(chapterId: Long): Boolean =
        File(pinnedRoot, "pages-$chapterId.txt").isFile || archive.isArchived(chapterId)
""",
)

rep(
    CACHE,
    """    fun isChapterDone(chapterId: Long): Boolean = File(pinnedRoot, "chapter-$chapterId.done").isFile
""",
    """    fun isChapterDone(chapterId: Long): Boolean =
        File(pinnedRoot, "chapter-$chapterId.done").isFile || archive.isArchived(chapterId)
""",
)

rep(
    CACHE,
    """    fun chapterPageCount(chapterId: Long): Int = runCatching {
        File(pinnedRoot, "chapter-$chapterId.done").readText().trim().toInt()
    }.getOrDefault(0)
""",
    """    fun chapterPageCount(chapterId: Long): Int {
        val marked = runCatching {
            File(pinnedRoot, "chapter-$chapterId.done").readText().trim().toInt()
        }.getOrNull()
        return marked ?: archive.storedKeys(chapterId).size
    }

    /** Copies a page of the chapter being translated into its staging folder. */
    fun stagePinned(chapterId: Long, key: String): Boolean {
        val picture = File(root, "$key.jpg")
        if (!picture.isFile) return false
        return archive.stagePage(chapterId, key, picture, File(root, "$key.json"))
    }

    /** Turns the staged pages of a chapter into its one archive. */
    fun finalizeChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
    ): Boolean = archive.finalizeChapter(mangaTitle, chapterId, chapterNo, chapterName) != null
""",
)

rep(
    CACHE,
    """        File(pinnedRoot, "pages-$chapterId.txt").delete()
        File(pinnedRoot, "chapter-$chapterId.done").delete()
        return removed
""",
    """        File(pinnedRoot, "pages-$chapterId.txt").delete()
        File(pinnedRoot, "chapter-$chapterId.done").delete()
        if (archive.deleteChapter(chapterId)) removed++
        return removed
""",
)

rep(
    CACHE,
    """    fun pinnedBytes(): Long = sizeOf(pinnedRoot)
""",
    """    fun pinnedBytes(): Long = sizeOf(pinnedRoot) + archive.sizeBytes()
""",
)

# a store-version bump must never take the archives with it
rep(
    CACHE,
    """                if (file.name != pinnedRoot.name) file.deleteRecursively()
""",
    """                if (file.name != pinnedRoot.name && file.name != ARCHIVE_DIR) file.deleteRecursively()
""",
)

rep(
    CACHE,
    """        const val VERSION = 4
""",
    """        const val VERSION = 4

        /** Finished chapters, one CBZ each: user content, never evicted and never wiped by a bump. */
        const val ARCHIVE_DIR = "Translated"
""",
)

need(CACHE, 'archive.chapterOfKey(key)')
need(CACHE, 'fun finalizeChapter(')
need(ARCHIVE, 'class TranslateArchive(context: Context)')


# packing a finished chapter into its one archive: the write path and the migration are the same
rep(
    CACHE,
    """    /** Copies a page of the chapter being translated into its staging folder. */""",
    """    /** Whether a finished chapter is still stored as loose files instead of its one archive. */
    fun needsPacking(chapterId: Long): Boolean =
        !archive.isArchived(chapterId) && File(pinnedRoot, "chapter-$chapterId.done").isFile

    /**
     * Packs a finished chapter's loose files into its one archive and then drops the loose copies.
     * The archive is written and renamed into place before anything is deleted, so a chapter is
     * never lost to a half written file. This is also the migration of the old layout.
     */
    fun packChapter(
        mangaTitle: String,
        chapterId: Long,
        chapterNo: String?,
        chapterName: String?,
    ): Boolean {
        if (archive.isArchived(chapterId)) return true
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

    /** Copies a page of the chapter being translated into its staging folder. */""",
)

rep(
    CACHE,
    """        /** Finished chapters, one CBZ each: user content, never evicted and never wiped by a bump. */
        const val ARCHIVE_DIR = "Translated"
""",
    """        /** Finished chapters, one CBZ each: user content, never evicted and never wiped by a bump. */
        const val ARCHIVE_DIR = "Translated"

        /** The keyless engine every stored page name is built with. */
        const val FAST_ENGINE = "fast"
""",
)

# the details screen packs what finished, which is also the migration
rep(
    VM,
    """    override fun rebuildTranslationMarks(chapterIds: Collection<Long>) {
        if (chapterIds.isEmpty()) return
""",
    """    override fun rebuildTranslationMarks(chapterIds: Collection<Long>) {
        if (chapterIds.isEmpty()) return
        packFinishedChapters(chapterIds)
""",
)

rep(
    VM,
    """    override fun rebuildTranslationMarks(chapterIds: Collection<Long>) {""",
    """    /**
     * Packs finished chapters into their one archive each. A chapter that is not packed yet keeps
     * working from its loose files, so this is a move rather than a prerequisite, and running it
     * again costs one map lookup per chapter.
     */
    private fun packFinishedChapters(chapterIds: Collection<Long>) {
        val details = mangaDetails.value ?: return
        val title = details.toContent().title
        if (title.isBlank()) return
        viewModelScope.launch(Dispatchers.IO) {
            val cache = org.skepsun.kototoro.reader.mangatranslate.TranslateCache(context)
            for (chapterId in chapterIds) {
                if (!cache.needsPacking(chapterId)) continue
                val chapter = details.allChapters.firstOrNull { it.id == chapterId } ?: continue
                val number = chapter.number
                    .takeIf { it > 0f }
                    ?.let { value -> if (value % 1f == 0f) value.toInt().toString() else value.toString() }
                runCatching {
                    cache.packChapter(title, chapterId, number, chapter.title)
                }.onSuccess { packed ->
                    if (packed) {
                        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                            "packed chapter=$chapterId originals kept",
                        )
                    }
                }
            }
        }
    }

    override fun rebuildTranslationMarks(chapterIds: Collection<Long>) {""",
)

text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1325':
    die('versionCode is %s, expected 1325 from r39' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1326', 1))

print('r40: one CBZ per translated chapter, scratch cache untouched, versionCode 1326')
