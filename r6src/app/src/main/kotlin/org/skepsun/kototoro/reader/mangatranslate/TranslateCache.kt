package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest

/**
 * Disk cache for translated pages: the rendered page (overlay baked in) plus the blocks, so a
 * page he already read opens translated with no network at all. Lives in filesDir, not cacheDir,
 * because the system may wipe cacheDir under storage pressure.
 */
class TranslateCache(context: Context) {

    private val appContext = context.applicationContext

    /** The folder he chose for translation files, or the app's own folder until he picks one. */
    private val root: File
        get() = TranslateSettings.storageRoot(appContext)

    /** Translations of downloaded chapters live here and are never evicted. */
    private val pinnedRoot: File
        get() = File(root, "pinned")



    init {
        // A layout change in the renderer makes every stored page stale: drop them once per version.
        val marker = File(root, ".version")
        val stored = runCatching { marker.readText().trim().toInt() }.getOrNull()
        if (stored != VERSION) {
            // Keep the pinned folder: chapters the user translated for offline reading are his.
            root.listFiles()?.forEach { file ->
                if (file.name != pinnedRoot.name) file.deleteRecursively()
            }
            root.mkdirs()
            runCatching { marker.writeText(VERSION.toString()) }
        }
        if (!SWEPT.getAndSet(true)) {
            // Off the drawing path: a sweep must never stand between a tap and the first page.
            Thread { runCatching { sweep() } }.apply { isDaemon = true }.start()
        }
    }

    fun key(pageId: Long, overlay: Boolean, engine: String): String {
        val raw = "$VERSION|$pageId|${TranslateSettings.SOURCE_LANGUAGE}|${TranslateSettings.TARGET_LANGUAGE}|$overlay|$engine"
        val digest = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }

    fun read(key: String): Pair<List<TranslateBlock>, Uri>? =
        readFrom(pinnedRoot, key) ?: readFrom(root, key)

    private fun readFrom(dir: File, key: String): Pair<List<TranslateBlock>, Uri>? {
        val json = File(dir, "$key.json")
        val jpg = File(dir, "$key.jpg")
        if (!json.isFile || !jpg.isFile) return null
        return try {
            val blocks = decode(json.readText())
            val now = System.currentTimeMillis()
            json.setLastModified(now)
            jpg.setLastModified(now)
            blocks to Uri.fromFile(jpg)
        } catch (e: Exception) {
            json.delete()
            jpg.delete()
            null
        }
    }

    fun isPinned(key: String): Boolean = File(pinnedRoot, "$key.jpg").isFile && File(pinnedRoot, "$key.json").isFile

    fun write(
        key: String,
        blocks: List<TranslateBlock>,
        bitmap: Bitmap,
        pinned: Boolean = false,
        renderStyle: String = TranslateSettings.renderStyle(appContext),
    ): Uri {
        val dir = if (pinned) pinnedRoot else root
        dir.mkdirs()
        val jpg = File(dir, "$key.jpg")
        val json = File(dir, "$key.json")
        val jpgPart = File(dir, "$key.jpg.part")
        FileOutputStream(jpgPart).use { out -> bitmap.compress(Bitmap.CompressFormat.JPEG, 88, out) }
        jpgPart.renameTo(jpg)
        val jsonPart = File(dir, "$key.json.part")
        jsonPart.writeText(encode(blocks, renderStyle))
        jsonPart.renameTo(json)
        if (!pinned) trim()
        forgetNames()
        return Uri.fromFile(jpg)
    }

    /**
     * Keeps a translation that was made while reading. The page being displayed keeps its file in
     * place, so it is copied, not moved.
     */
    fun promote(key: String) {
        forgetNames()
        val source = File(root, "$key.jpg")
        val target = File(pinnedRoot, "$key.jpg")
        if (target.isFile) return
        pinnedRoot.mkdirs()
        runCatching {
            if (source.isFile) source.copyTo(target, overwrite = true)
            val sourceJson = File(root, "$key.json")
            if (sourceJson.isFile) sourceJson.copyTo(File(pinnedRoot, "$key.json"), overwrite = true)
        }
    }

    /** The key of a stored translation of this page, whichever folder it is in. */
    /**
     * The names of the files in the store, read once and reused until something is written. Asking
     * "is this page stored?" a page at a time cost a stat per page per chapter, and a details screen
     * with a few hundred translated chapters spent seconds doing nothing but that.
     */
    @Volatile
    private var names: Set<String>? = null

    private fun storeNames(): Set<String> {
        names?.let { return it }
        val collected = HashSet<String>(1024)
        root.list()?.let { collected.addAll(it) }
        pinnedRoot.list()?.let { collected.addAll(it) }
        names = collected
        return collected
    }

    private fun forgetNames() {
        names = null
    }

    /** The stored key of every page in the list, or null where nothing is stored. */
    fun storedKeys(pageIds: List<Long>): List<String?> {
        val known = storeNames()
        return pageIds.map { pageId ->
            val plain = key(pageId, false, "fast")
            val overlay = key(pageId, true, "fast")
            when {
                known.contains("$plain.jpg") -> plain
                known.contains("$overlay.jpg") -> overlay
                else -> null
            }
        }
    }

    /** How many of these pages were read and had no usable text. */
    fun settledPages(pageIds: List<Long>): Int {
        val known = storeNames()
        return pageIds.count { known.contains(noTextName(it)) }
    }

    fun hasManifest(chapterId: Long): Boolean = File(pinnedRoot, "pages-$chapterId.txt").isFile

    fun findKey(pageId: Long): String? {
        for (overlay in booleanArrayOf(false, true)) {
            val key = key(pageId, overlay, "fast")
            if (File(root, "$key.jpg").isFile || File(pinnedRoot, "$key.jpg").isFile) return key
        }
        return null
    }

    /** The pages of a chapter, so a chapter can be checked without opening it again. */
    fun writeManifest(chapterId: Long, pageIds: List<Long>) {
        pinnedRoot.mkdirs()
        runCatching { File(pinnedRoot, "pages-$chapterId.txt").writeText(pageIds.joinToString(",")) }
    }

    fun manifest(chapterId: Long): List<Long>? {
        val file = File(pinnedRoot, "pages-$chapterId.txt")
        if (!file.isFile) return null
        return runCatching {
            file.readText().split(',').mapNotNull { it.trim().toLongOrNull() }
        }.getOrNull()
    }

    /** Forgets one stored page, in both folders. */
    fun delete(key: String) {
        for (dir in arrayOf(root, pinnedRoot)) {
            File(dir, "$key.jpg").delete()
            File(dir, "$key.json").delete()
        }
    }

    /** Forgets everything stored for one chapter: its pages, its page list and its marker. */
    fun clearChapter(chapterId: Long): Int {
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
        File(pinnedRoot, "pages-$chapterId.txt").delete()
        File(pinnedRoot, "chapter-$chapterId.done").delete()
        return removed
    }

    /**
     * Removes half written pictures and pairs whose other half went missing. Only the two files a
     * stored page is made of are ever considered: chapter markers and page lists are not pictures
     * and must survive, or every translated chapter loses its mark on the next launch.
     */
    fun sweep() {
        forgetNames()
        for (dir in arrayOf(root, pinnedRoot)) {
            val files = dir.listFiles() ?: continue
            for (file in files) {
                if (!file.isFile) continue
                if (file.name.endsWith(".part")) {
                    file.delete()
                    continue
                }
                val isPicture = file.name.endsWith(".jpg")
                val isData = file.name.endsWith(".json")
                if (!isPicture && !isData) continue
                val name = file.name.substringBeforeLast('.')
                val other = File(dir, if (isPicture) "$name.json" else "$name.jpg")
                if (!other.isFile) file.delete()
            }
        }
    }

    fun markChapterDone(chapterId: Long, pages: Int) {
        forgetNames()
        pinnedRoot.mkdirs()
        runCatching { File(pinnedRoot, "chapter-$chapterId.done").writeText(pages.toString()) }
    }

    fun isChapterDone(chapterId: Long): Boolean = File(pinnedRoot, "chapter-$chapterId.done").isFile

    /**
     * A page that was read and had no usable text. Remembered so the page is not downloaded and
     * read again on every batch, and so a chapter made of such pages can still count as done.
     */
    fun markNoText(pageId: Long) {
        forgetNames()
        runCatching { File(root, noTextName(pageId)).writeText("1") }
    }

    fun hasNoText(pageId: Long): Boolean = File(root, noTextName(pageId)).isFile

    private fun noTextName(pageId: Long): String = ".notext-$pageId"

    fun chapterPageCount(chapterId: Long): Int = runCatching {
        File(pinnedRoot, "chapter-$chapterId.done").readText().trim().toInt()
    }.getOrDefault(0)

    fun sizeBytes(): Long = sizeOf(root)

    /**
     * Moves what is already stored to another folder, so a new location starts with the chapters
     * he already translated. Chapter markers and page lists travel with the pictures; a file that
     * already exists in the target is kept and the source copy dropped.
     */
    fun relocateTo(target: File): Int {
        val from = root
        if (from.absolutePath == target.absolutePath) return 0
        var moved = 0
        fun copyDir(source: File, destination: File) {
            destination.mkdirs()
            for (file in source.listFiles().orEmpty()) {
                val out = File(destination, file.name)
                if (file.isDirectory) {
                    copyDir(file, out)
                    if (file.listFiles().isNullOrEmpty()) file.delete()
                    continue
                }
                if (out.isFile) {
                    file.delete()
                    continue
                }
                val done = file.renameTo(out) ||
                    runCatching { file.copyTo(out, overwrite = false); true }.getOrDefault(false)
                if (done) {
                    moved++
                    file.delete()
                }
            }
        }
        copyDir(from, target)
        runCatching { File(target, ".version").writeText(VERSION.toString()) }
        return moved
    }

    fun pinnedBytes(): Long = sizeOf(pinnedRoot)

    private fun sizeOf(dir: File): Long = dir.listFiles()?.filter { it.isFile }?.sumOf { it.length() } ?: 0L

    fun clear() {
        root.deleteRecursively()
        root.mkdirs()
        runCatching { File(root, ".version").writeText(VERSION.toString()) }
    }

    private fun trim() {
        val files = root.listFiles()?.filter { it.isFile && !it.name.startsWith(".") } ?: return
        var total = files.sumOf { it.length() }
        if (total <= MAX_BYTES) return
        val groups = files.groupBy { it.name.substringBefore('.') }
        val oldestFirst = groups.values.sortedBy { group -> group.maxOfOrNull { it.lastModified() } ?: 0L }
        for (group in oldestFirst) {
            if (total <= MAX_BYTES) break
            for (file in group) {
                total -= file.length()
                file.delete()
            }
        }
    }

    private fun encode(blocks: List<TranslateBlock>, renderStyle: String): String {
        val arr = JSONArray()
        for (b in blocks) {
            arr.put(
                JSONObject()
                    .put("o", b.original)
                    .put("t", b.translated)
                    .put("l", b.left.toDouble())
                    .put("u", b.top.toDouble())
                    .put("r", b.right.toDouble())
                    .put("d", b.bottom.toDouble()),
            )
        }
        return JSONObject().put("v", VERSION).put("rv", RENDER_VERSION).put("style", renderStyle).put("blocks", arr).toString()
    }

    /** Whether this page was drawn by the current renderer, so an old drawing can be replaced. */
    fun isRenderCurrent(key: String): Boolean {
        val json = File(if (isPinned(key)) pinnedRoot else root, "$key.json")
        if (!json.isFile) return false
        return runCatching {
            val data = JSONObject(json.readText())
            data.optInt("rv", 1) == RENDER_VERSION && data.optString("style") == TranslateSettings.renderStyle(appContext)
        }.getOrDefault(false)
    }

    private fun decode(text: String): List<TranslateBlock> {
        val rootObj = JSONObject(text)
        val arr = rootObj.optJSONArray("blocks") ?: JSONArray(text)
        val out = ArrayList<TranslateBlock>(arr.length())
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val translated = o.optString("t", "")
            if (translated.isBlank()) continue
            out += TranslateBlock(
                original = o.optString("o", ""),
                translated = translated,
                left = o.optDouble("l").toFloat(),
                top = o.optDouble("u").toFloat(),
                right = o.optDouble("r").toFloat(),
                bottom = o.optDouble("d").toFloat(),
            )
        }
        return out
    }

    private companion object {
        val SWEPT = java.util.concurrent.atomic.AtomicBoolean(false)

        const val VERSION = 4

        /** Bumped whenever the drawing changes: a stored page from an older one is drawn again. */
        const val RENDER_VERSION = 5
        const val MAX_BYTES = 150L * 1024L * 1024L
    }
}
