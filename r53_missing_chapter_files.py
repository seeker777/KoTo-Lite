#!/usr/bin/env python3
"""KoTo Lite r53: a chapter whose files were deleted opens online again.

Ahmed (r52, translation better): he deleted chapter 171's translation
file and the downloaded chapter itself, then opening it dead-ended on a
"Can't open InputStream" dialog. It should open normally and load fresh.

Mechanism, general: stale local state outlived the files. The reader's
local-chapter fallback re-asked the chapter's own (local) source with the
local url, so it just retried the missing file and threw; a stored page
list / cached page list could still point at deleted local pages; the
first (snapshot) details emission could surface its load error as a
dialog even when a later emission loaded fine; and the translation
archive index/badge kept claiming a chapter whose CBZ was deleted.

Fixes:
- ChaptersLoader keeps each chapter's remote identity from the details
  and, when local pages are missing/unreadable (deleted, partial or
  corrupt CBZ, missing entries), falls back to loading that chapter
  from its source online. Stored/cached page lists pointing at missing
  local files are dropped and refetched (cache invalidated once).
- LocalContentParser returns no pages for a missing file instead of
  throwing "Can't open InputStream"; a missing index file is rebuilt.
- ReaderViewModel does not surface a snapshot-emission load failure,
  and a later successful load clears an earlier error.
- TranslateArchive prunes index/key entries whose CBZ is gone;
  ChapterTranslationStatus.prime removes DONE/PARTIAL marks whose
  translation files no longer exist, so badges match the disk.
Translation itself unchanged: fusha, chapter without Gemini, Gemini
kept for reader pages.
"""
import sys

BASE = 'app/src/main/kotlin/org/skepsun/kototoro/'
LOADER = BASE + 'reader/domain/ChaptersLoader.kt'
DETAILS = BASE + 'details/data/ContentDetails.kt'
PARSER = BASE + 'local/data/input/LocalMangaParser.kt'
READER_VM = BASE + 'reader/ui/ReaderViewModel.kt'
ARCHIVE = BASE + 'reader/mangatranslate/TranslateArchive.kt'
STATUS = BASE + 'reader/mangatranslate/ChapterTranslationStatus.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r53: ' + message)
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


def replace_between(path, start, end, new):
    text = read(path)
    i = text.find(start)
    if i < 0 or text.count(start) != 1:
        die(f'{path}: start anchor not unique: {start[:120]!r}')
    j = text.find(end, i)
    if j < 0:
        die(f'{path}: end anchor missing: {end[:120]!r}')
    write(path, text[:i] + new + text[j:])


# ------------------------------------------------- remote chapter identity
rep(DETAILS, """    fun filterChapters(branch: String?) = copy(""",
    """    /**
     * The chapter as its source knows it, before a downloaded copy replaced it in
     * [allChapters]. The reader needs this to load the chapter online again when the
     * downloaded files were deleted outside the app.
     */
    fun remoteChapter(chapterId: Long): ContentChapter? =
        manga.chapters?.firstOrNull { it.id == chapterId && !it.url.isLocalChapterUrl() }

    fun filterChapters(branch: String?) = copy(""")

# ------------------------------------------------------------- ChaptersLoader
rep(LOADER, """    private val chapters = LongSparseArray<ContentChapter>()""",
    """    private val chapters = LongSparseArray<ContentChapter>()

    /** Each chapter's remote identity, for when its downloaded files are gone. */
    private val remoteChapters = LongSparseArray<ContentChapter>()""")

rep(LOADER, """        mangaId = manga.id
        chapters.clear()
        manga.allChapters.forEach {
            chapters.put(it.id, it)
        }""",
    """        mangaId = manga.id
        chapters.clear()
        remoteChapters.clear()
        manga.allChapters.forEach {
            chapters.put(it.id, it)
            manga.remoteChapter(it.id)?.let { remote -> remoteChapters.put(it.id, remote) }
        }""")

replace_between(
    LOADER,
    "        val basePages = when {",
    "        return basePages.mapIndexed { index, page ->",
    '''        val basePages = if (chapter.isLocalPageSource()) {
            // A downloaded chapter whose files are gone (deleted outside the app, a partial
            // or corrupt archive) must not dead-end the reader on "Can't open InputStream":
            // read the local copy while it is really there, otherwise load the chapter
            // from its source again, exactly like a chapter that was never downloaded.
            val local = runCatching {
                org.skepsun.kototoro.local.data.input.LocalContentParser(
                    android.net.Uri.parse(chapter.url),
                ).getPages(chapter)
            }.getOrDefault(emptyList())
            if (local.isNotEmpty() && !local.hasMissingLocalPages()) {
                local
            } else {
                org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                    "local chapter missing chapter=${chapter.id}, reading from the source",
                )
                loadRemoteChapter(chapter)
                    ?: throw java.io.IOException(
                        "This chapter's downloaded files are missing and it could not be loaded from its source",
                    )
            }
        } else {
            loadRemoteChapter(chapter)
                ?: throw java.io.IOException("chapter page list unavailable")
        }
''')

rep(LOADER, """    private fun ContentChapter.isLocalPageSource(): Boolean {""",
    '''    /**
     * The chapter's pages from its source, or null when it has no remote identity or the
     * source cannot answer. A stored or cached page list that points at local files which
     * no longer exist is stale state from a deleted download: it is dropped and refetched,
     * never handed to the reader.
     */
    private suspend fun loadRemoteChapter(chapter: ContentChapter): List<ContentPage>? {
        val remote = remoteChapters[chapter.id]
            ?: chapter.takeIf { !it.source.isLocal && !it.isLocalPageSource() }
            ?: return null
        val repo = mangaRepositoryFactory.create(remote.source)
        var stored = readPageList(remote)?.takeIf { !it.hasMissingLocalPages() }
        if (stored == null) {
            // Whatever was remembered for this chapter pointed at deleted files.
            runCatching { pageListFile(remote.id).delete() }
        }
        // A chapter whose list is already known opens from it: offline there is nothing to
        // ask, online the source gets a short turn before the stored list is used.
        val remotePages = if (networkState.isOfflineOrRestricted() && stored != null) {
            stored
        } else {
            var fetched = fetchPages(repo, remote)
            if (fetched != null && (fetched.isEmpty() || fetched.hasMissingLocalPages())) {
                // The repository answered from a cache built while the download existed.
                (repo as? org.skepsun.kototoro.core.parser.CachingContentRepository)?.invalidateCache()
                fetched = fetchPages(repo, remote)
            }
            when {
                fetched != null && fetched.isNotEmpty() && !fetched.hasMissingLocalPages() ->
                    fetched.also { writePageList(remote, it) }
                stored != null -> stored
                else -> return null
            }
        }
        if (remotePages.size == 1 && remote.isPageEbookChapter(remotePages)) {
            val pageUri = remotePages[0].url.toUri()
            if (
                pageUri.isFileUri() ||
                pageUri.isZipUri() ||
                pageUri.isContentZipUri() ||
                pageUri.isPdfPageUri() ||
                pageUri.scheme == "content"
            ) {
                val localPages = runCatching {
                    org.skepsun.kototoro.local.data.input.LocalContentParser(pageUri).getPages(
                        remote.copy(url = remotePages[0].url),
                    )
                }.getOrDefault(emptyList())
                if (localPages.isNotEmpty() && !localPages.hasMissingLocalPages()) {
                    return localPages
                }
            }
        }
        return remotePages
    }

    private suspend fun fetchPages(
        repo: ContentRepository,
        chapter: ContentChapter,
    ): List<ContentPage>? = try {
        kotlinx.coroutines.withTimeoutOrNull(PAGE_LIST_TIMEOUT_MS) {
            repo.getPages(chapter)
        }
    } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
    } catch (e: Exception) {
        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
            "page list fetch failed chapter=${chapter.id}: ${e.message ?: e::class.java.simpleName}",
        )
        null
    }

    /**
     * True when any page is a local file/archive entry that is no longer there (or is
     * empty/corrupt), so the list cannot be read as it stands. Remote pages never count.
     */
    private fun List<ContentPage>.hasMissingLocalPages(): Boolean {
        val zipEntries = HashMap<String, Map<String, Long>?>()
        for (page in this) {
            val uri = page.url.toUri()
            val missing = when {
                uri.isZipUri() -> {
                    val path = uri.path ?: uri.schemeSpecificPart
                    val entries = zipEntries.getOrPut(path) {
                        runCatching {
                            java.util.zip.ZipFile(java.io.File(path)).use { zip ->
                                zip.entries().asSequence().associate { it.name to it.size }
                            }
                        }.getOrNull()
                    }
                    val size = entries?.get(uri.fragment.orEmpty())
                    size == null || size == 0L
                }
                uri.isContentZipUri() -> runCatching {
                    org.skepsun.kototoro.core.util.ContentZipArchive
                        .entrySize(context.contentResolver, uri)
                }.getOrNull().let { it == null || it == 0L }
                uri.isFileUri() || uri.scheme == "file+pdf" -> {
                    val file = java.io.File(uri.path ?: uri.schemeSpecificPart)
                    !file.isFile || file.length() == 0L
                }
                uri.scheme == "content" -> runCatching {
                    context.contentResolver.openAssetFileDescriptor(uri, "r")?.use { it.length }
                }.getOrNull().let { it == null || it == 0L }
                else -> false
            }
            if (missing) return true
        }
        return false
    }

    private fun ContentChapter.isLocalPageSource(): Boolean {''')

# ------------------------------------------------------- LocalContentParser
rep(PARSER, """    suspend fun getPages(chapter: ContentChapter): List<ContentPage> {
        uniFile?.let { file ->""",
    """    suspend fun getPages(chapter: ContentChapter): List<ContentPage> {
        uniFile?.let { file ->
            // Deleted outside the app: no pages, not a "Can't open InputStream" dead end.
            // The reader falls back to the chapter's source on an empty list.
            if (!file.exists()) return emptyList()""")

rep(PARSER, """        val index = file.findFile(ENTRY_NAME_INDEX)
            ?.openInputStream()
            ?.bufferedReader()
            ?.use { ContentIndex(it.readText()) }
            ?: createUniFileIndex(file, withDetails)""",
    """        val index = file.findFile(ENTRY_NAME_INDEX)
            ?.takeIf { it.exists() && it.isFile }
            ?.let { indexFile ->
                runCatching {
                    indexFile.openInputStream().bufferedReader().use { ContentIndex(it.readText()) }
                }.getOrNull()
            }
            ?: createUniFileIndex(file, withDetails)""")

# ------------------------------------------------------------- ReaderViewModel
rep(READER_VM, """                            try {
                                chaptersLoader.loadSingleChapter(newState.chapterId)
                            } catch (e: Exception) {
                                readingState.value = null // try next time
                                exception = e.mergeWith(exception)
                                return@collect
                            }""",
    """                            try {
                                chaptersLoader.loadSingleChapter(newState.chapterId)
                                // A later emission loaded fine: an earlier snapshot failure
                                // (e.g. files deleted since) is not an error to show him.
                                exception = null
                            } catch (e: Exception) {
                                readingState.value = null // try next time
                                if (details.isLoaded) {
                                    exception = e.mergeWith(exception)
                                }
                                return@collect
                            }""")

# ---------------------------------------------------------- TranslateArchive
rep(ARCHIVE, """    /** The chapter that holds this stored page, or null when no archive has it. */
    fun chapterOfKey(key: String): Long? = loadKeys()[key]

    fun archiveOf(chapterId: Long): File? = loadIndex()[chapterId]?.let { File(root(), it) }

    fun isArchived(chapterId: Long): Boolean = archiveOf(chapterId)?.isFile == true""",
    """    /** The chapter that holds this stored page, or null when no archive has it. */
    fun chapterOfKey(key: String): Long? {
        val chapterId = loadKeys()[key] ?: return null
        if (archiveOf(chapterId)?.isFile == true) return chapterId
        // The archive was deleted outside the app: the key index must not keep
        // claiming the page (and its chapter) is translated.
        pruneChapter(chapterId)
        return null
    }

    fun archiveOf(chapterId: Long): File? = loadIndex()[chapterId]?.let { File(root(), it) }

    fun isArchived(chapterId: Long): Boolean {
        if (archiveOf(chapterId)?.isFile == true) return true
        if (loadIndex().containsKey(chapterId)) pruneChapter(chapterId)
        return false
    }

    /** Forgets a chapter whose archive file is gone, in memory and in both index files. */
    private fun pruneChapter(chapterId: Long) {
        entryCache.remove(chapterId)
        var changed = index.remove(chapterId) != null
        if (keyIndex.values.removeAll { it == chapterId }) changed = true
        if (changed) {
            saveIndex()
            saveKeys()
        }
    }""")

rep(ARCHIVE, """        val archive = archiveOf(chapterId) ?: return emptySet()
        val names = runCatching {""",
    """        val archive = archiveOf(chapterId)?.takeIf { it.isFile } ?: run {
            if (loadIndex().containsKey(chapterId)) pruneChapter(chapterId)
            return emptySet()
        }
        val names = runCatching {""")

# --------------------------------------------------- ChapterTranslationStatus
rep(STATUS, """        val known = state.value
        val missing = chapterIds.filter { it !in known }
        if (missing.isEmpty()) return""",
    """        val known = state.value
        // Chapters already marked are re-checked too: a translation file deleted
        // outside the app must lose its badge, not keep it for the whole session.
        val missing = chapterIds.filter {
            it !in known || known[it]?.state == State.DONE || known[it]?.state == State.PARTIAL
        }
        if (missing.isEmpty()) return""")

rep(STATUS, """            val found = missing.mapNotNull { id ->
                if (!cache.isChapterDone(id)) return@mapNotNull null
                val pages = cache.chapterPageCount(id)
                id to Status(State.DONE, pages, pages)
            }
            if (found.isNotEmpty()) {
                state.value = state.value + found.toMap()
            }""",
    """            val found = missing.mapNotNull { id ->
                if (!cache.isChapterDone(id)) return@mapNotNull null
                val pages = cache.chapterPageCount(id)
                id to Status(State.DONE, pages, pages)
            }
            val foundIds = found.mapTo(HashSet()) { it.first }
            val stale = missing.filter { id ->
                id !in foundIds &&
                    (state.value[id]?.state == State.DONE || state.value[id]?.state == State.PARTIAL)
            }
            if (stale.isNotEmpty()) {
                checked.removeAll(stale.toSet())
                state.value = state.value - stale.toSet()
            }
            if (found.isNotEmpty()) {
                state.value = state.value + found.toMap()
            }""")

# ------------------------------------------------------------------ version
rep(GRADLE, 'versionCode = 1338', 'versionCode = 1339')

need(LOADER, 'loadRemoteChapter')
need(LOADER, 'hasMissingLocalPages')
need(DETAILS, 'fun remoteChapter')
need(PARSER, 'if (!file.exists()) return emptyList()')
need(READER_VM, 'exception = null')
need(ARCHIVE, 'pruneChapter')
need(STATUS, 'val stale = missing.filter')
need(GRADLE, 'versionCode = 1339')
print('r53 applied')
