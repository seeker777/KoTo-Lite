#!/usr/bin/env python3
"""KoTo Lite r42: a chapter with no-text pages still packs into its CBZ.

r41 only packed a chapter whose queue run ended with every page counted done. A page
with no usable text is settled as skipped, not done, so one blank or credits page kept
the whole chapter loose in pinned/ forever: no done marker, needsPacking stayed false,
and the details screen never packed it either. He saw exactly that: a finished chapter
as hundreds of hash-named files and no CBZ.

So skipped pages count as settled for completion, packing no longer waits for the done
marker (a manifest whose pages are stored is enough), a partly failed chapter packs
what it has and repacks in place when the missing pages land later, and loose copies
of pages already inside an archive are dropped wherever they are found.
"""
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
CACHE = PKG + '/TranslateCache.kt'
ARCHIVE = PKG + '/TranslateArchive.kt'
RUNNER = PKG + '/TranslateRunner.kt'
VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r42: ' + message)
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


need(CACHE, 'fun packChapter(')
need(ARCHIVE, 'fun finalizeChapter(')
need(RUNNER, 'val complete = failed == 0 && done == pages.size')

# ------------------------------------------------- packing does not wait for the done marker

rep(
    CACHE,
    """    fun needsPacking(chapterId: Long): Boolean =
        File(pinnedRoot, "chapter-$chapterId.done").isFile ||
            (archive.isArchived(chapterId) && File(pinnedRoot, "pages-$chapterId.txt").isFile)
""",
    """    fun needsPacking(chapterId: Long): Boolean {
        if (File(pinnedRoot, "chapter-$chapterId.done").isFile) return true
        val pages = manifest(chapterId).orEmpty()
        if (pages.isEmpty()) return false
        // A chapter whose pages are all stored or settled is finished whether or not a run
        // ever marked it done: a no-text page is skipped, not done, and that alone used to
        // keep the whole chapter loose forever.
        val stored = storedKeys(pages, chapterId).count { it != null }
        return stored + settledPages(pages) >= pages.size ||
            (archive.isArchived(chapterId) && stored > 0)
    }
""",
)

# A partly packed chapter repacks: the pages already in its archive are staged again
# beside the loose ones, so the new archive holds the whole chapter, not only the tail.
rep(
    ARCHIVE,
    """    fun stagedKeys(chapterId: Long): Set<String> =
""",
    """    /** Stages every page the chapter's archive already holds, for a repack. */
    fun stageArchived(chapterId: Long): Int {
        val archive = archiveOf(chapterId) ?: return 0
        val dir = stageDir(chapterId).apply { mkdirs() }
        var staged = 0
        runCatching {
            ZipFile(archive).use { zip ->
                for (entry in zip.entries()) {
                    if (entry.name == COMIC_INFO) continue
                    zip.getInputStream(entry).use { input ->
                        File(dir, entry.name).outputStream().use { output -> input.copyTo(output) }
                    }
                    if (entry.name.endsWith(".jpg")) staged++
                }
            }
        }
        return staged
    }

    fun stagedKeys(chapterId: Long): Set<String> =
""",
)

# A repack lands on the archive that is already there, under its own name, instead of
# leaving a second numbered copy beside it.
rep(
    ARCHIVE,
    """        val dir = mangaDir(mangaTitle).apply { mkdirs() }
        val name = uniqueName(dir, archiveName(chapterNo, chapterName))
        val target = File(dir, name)
""",
    """        val existing = archiveOf(chapterId)?.takeIf { it.isFile }
        val dir = (existing?.parentFile ?: mangaDir(mangaTitle)).apply { mkdirs() }
        val name = existing?.name ?: uniqueName(dir, archiveName(chapterNo, chapterName))
        val target = File(dir, name)
""",
)
rep(
    ARCHIVE,
    """        val relative = File(safeName(mangaTitle), name).path
""",
    """        val relative = existing?.let { loadIndex()[chapterId] }
            ?: File(safeName(mangaTitle), name).path
""",
)

# The new archive is read back before it replaces the old one, so a repack that went
# wrong leaves the chapter exactly as it was.
rep(
    ARCHIVE,
    """        if (target.isFile) target.delete()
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
""",
    """        // Read the archive back before anything is deleted anywhere: a chapter is never lost to a
        // file that was written but cannot be read.
        val verified = runCatching {
            ZipFile(temporary).use { zip ->
                val names = zip.entries().asSequence().map { it.name }.toSet()
                pictures.all { names.contains(it.name) }
            }
        }.getOrDefault(false)
        if (!verified) {
            temporary.delete()
            return null
        }
        if (target.isFile) target.delete()
        if (!temporary.renameTo(target)) {
            temporary.delete()
            return null
        }
""",
)

# packChapter: an archived chapter with loose pages left repacks instead of only
# cleaning, and a chapter with no manifest but loose pages still packs what it has.
rep(
    CACHE,
    """        val pages = manifest(chapterId).orEmpty()
        if (archive.isArchived(chapterId)) {
            // Packed by r40, which kept the originals. The archive has been read since, so the
            // loose copies it provably holds can go now.
            return cleanupArchivedChapter(chapterId, pages)
        }
        if (pages.isEmpty()) return false
        var staged = 0
""",
    """        val pages = manifest(chapterId).orEmpty()
        if (pages.isEmpty() && !archive.isArchived(chapterId)) return false
        var staged = archive.stageArchived(chapterId)
""",
)
rep(
    CACHE,
    """        if (staged == 0) return false
        val written = archive.finalizeChapter(mangaTitle, chapterId, chapterNo, chapterName) != null
        if (!written) return false
""",
    """        if (staged == 0) {
            TranslateStore.record("pack chapter=$chapterId nothing staged pages=${pages.size}")
            return false
        }
        val written = archive.finalizeChapter(mangaTitle, chapterId, chapterNo, chapterName) != null
        if (!written) {
            TranslateStore.record("pack chapter=$chapterId archive write failed staged=$staged")
            return false
        }
""",
)

# A loose page goes when the archive holds its picture. Its blocks file was staged
# beside the picture, so a blocks entry missing from the archive means there never
# was one to lose.
rep(
    CACHE,
    """        val removable = archive.storedKeys(chapterId).filter { entries.contains("$it.json") }
""",
    """        val removable = archive.storedKeys(chapterId)
""",
)

# Loose copies of archived pages go wherever they sit in pinned/, manifest or not:
# that folder should hold only chapters still being translated.
rep(
    CACHE,
    """    /** Every chapter r40 packed while keeping its originals, cleaned up in one pass. */
    private fun cleanupArchivedLoose() {
        val files = pinnedRoot.listFiles() ?: return
""",
    """    /** Every chapter r40 packed while keeping its originals, cleaned up in one pass. */
    private fun cleanupArchivedLoose() {
        val files = pinnedRoot.listFiles() ?: return
        for (file in files) {
            if (!file.isFile) continue
            val stem = file.name.substringBefore('.')
            val isPage = stem.length == 64 &&
                stem.all { it in '0'..'9' || it in 'a'..'f' } &&
                (file.name.endsWith(".jpg") || file.name.endsWith(".json"))
            if (isPage && archive.chapterOfKey(stem) != null) file.delete()
        }
""",
)

# ------------------------------------------------- skipped pages are settled, not missing

rep(
    RUNNER,
    """            val complete = failed == 0 && done == pages.size
            ChapterTranslationStatus.set(
                chapterId,
                ChapterTranslationStatus.Status(
                    if (complete) ChapterTranslationStatus.State.DONE else ChapterTranslationStatus.State.PARTIAL,
                    done,
                    pages.size,
                ),
            )
            if (complete) {
                cache(context).markChapterDone(chapterId, pages.size)
                if (!mangaTitle.isNullOrBlank()) {
                    val packed = runCatching {
                        cache(context).packChapter(mangaTitle, chapterId, chapterNo, chapterName)
                    }.getOrDefault(false)
                    TranslateStore.record("packed chapter=$chapterId loose files removed=$packed")
                }
            }
""",
    """            // A skipped page had no usable text and is settled: it counts towards a
            // finished chapter exactly like a translated one. Counting only done pages
            // kept every chapter with a blank or credits page loose forever.
            val settled = done + skipped
            val complete = failed == 0 && settled == pages.size
            ChapterTranslationStatus.set(
                chapterId,
                ChapterTranslationStatus.Status(
                    if (complete) ChapterTranslationStatus.State.DONE else ChapterTranslationStatus.State.PARTIAL,
                    settled,
                    pages.size,
                ),
            )
            if (complete) {
                cache(context).markChapterDone(chapterId, pages.size)
            }
            // Pack what the run produced, finished or not: the CBZ is the chapter, and a
            // later run that lands the missing pages repacks the same archive in place.
            if (done > 0 && !mangaTitle.isNullOrBlank()) {
                val packed = runCatching {
                    cache(context).packChapter(mangaTitle, chapterId, chapterNo, chapterName)
                }.getOrDefault(false)
                TranslateStore.record(
                    "packed chapter=$chapterId loose files removed=$packed " +
                        "done=$done skipped=$skipped failed=$failed",
                )
            }
""",
)

# The details screen says what packing did, success or not, so a chapter that stays
# loose leaves a reason in the log instead of silence.
rep(
    VM,
    """                }.onSuccess { packed ->
                    if (packed) {
                        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                            "packed chapter=$chapterId loose files removed",
                        )
                    }
                }
""",
    """                }.onSuccess { packed ->
                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                        "pack chapter=$chapterId from details loose files removed=$packed",
                    )
                }.onFailure { error ->
                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                        "pack chapter=$chapterId from details failed: " +
                            (error.message ?: error::class.java.simpleName),
                    )
                }
""",
)

rep(GRADLE, '\t\tversionCode = 1327', '\t\tversionCode = 1328')

print('r42: no-text pages no longer keep a chapter loose, versionCode 1328')
