#!/usr/bin/env python3
"""KoTo Lite r54: deleted chapter really loads from its source.

Ahmed tested r53 on chapter 171 (translation + download files deleted):
dialog "This chapter's downloaded files are missing and it could not be
loaded from its source". The fallback never found the remote chapter.

Root cause: r53 matched the remote twin by chapter id only. A downloaded
chapter's id is a hash of its local file path (LocalContentParser), never
the source's chapter id -- mergeChapters() already knows this and matches
local to remote by number/title. So remoteChapters was empty, the local
chapter's source is local, and loadRemoteChapter returned null at once.

Fix, general:
- ContentDetails.remoteChapterFor(chapter) matches the remote twin the way
  mergeChapters does, strongest first: same id; chapter number parsed from
  the local title/file name (e.g. "Chapter 171", "171.cbz") against the
  remote number (branch-preferred, then unique); the chapter's number
  field; normalised title equality. Same matcher runs over a freshly
  fetched chapter list.
- ChaptersLoader keeps the details; when no twin is known (snapshot
  emission, stale list) it reconstructs it: fetch the manga's chapter list
  fresh from its actual source (CHAPTERS_REFRESH, then FORCE_REFRESH) and
  match by number/title, then fetch pages exactly like a chapter that was
  never downloaded. Stored page lists are also checked under the local id.
- Page fetch retries once with a longer turn before giving up, and every
  step is recorded in the diagnostic trail (copy-log) with the reason.
Translation unchanged (r52/r53 preserved). Also: delete-translation gets a
distinct translate+trash icon (Ahmed: two identical trash icons in the
selection toolbar), with Delete translation / Delete download labels.
"""
import sys

BASE = 'app/src/main/kotlin/org/skepsun/kototoro/'
LOADER = BASE + 'reader/domain/ChaptersLoader.kt'
DETAILS = BASE + 'details/data/ContentDetails.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r54: ' + message)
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


# ---------------------------------------------------------- ContentDetails
rep(DETAILS, """    fun remoteChapter(chapterId: Long): ContentChapter? =
        manga.chapters?.firstOrNull { it.id == chapterId && !it.url.isLocalChapterUrl() }
""",
    """    fun remoteChapter(chapterId: Long): ContentChapter? =
        manga.chapters?.firstOrNull { it.id == chapterId && !it.url.isLocalChapterUrl() }

    /** The manga as its source knows it, or null for a purely local title. */
    fun remoteManga(): Content? = manga.takeIf { !it.isLocal }

    /**
     * The remote twin of a downloaded chapter. A downloaded chapter's id is a hash of
     * its local file path, never the source's chapter id, so matching by id alone (r53)
     * finds nothing and the reader cannot fall back to the source when the files were
     * deleted. Match the way [mergeChapters] does, strongest signal first.
     */
    fun remoteChapterFor(chapter: ContentChapter): ContentChapter? =
        matchRemoteChapter(chapter, manga.chapters.orEmpty())

    companion object {

        /** [local]'s twin among [candidates], or null when nothing matches safely. */
        fun matchRemoteChapter(
            local: ContentChapter,
            candidates: List<ContentChapter>,
        ): ContentChapter? {
            val remote = candidates.filter { !it.url.isLocalChapterUrl() }
            if (remote.isEmpty()) return null
            remote.firstOrNull { it.id == local.id }?.let { return it }
            // The number in the downloaded file's name/title ("Chapter 171", "171.cbz")
            // is the chapter number; the local number field is only its order in the
            // folder, so the parsed number wins over it.
            for (number in parsedChapterNumbers(local)) {
                val byNumber = remote.filter { it.number == number }
                byNumber.firstOrNull { it.branch == local.branch }?.let { return it }
                if (byNumber.size == 1) return byNumber[0]
            }
            if (local.number > 0f) {
                val byNumber = remote.filter { it.number == local.number }
                byNumber.firstOrNull {
                    it.branch == local.branch && sameChapterTitle(it, local)
                }?.let { return it }
                byNumber.firstOrNull { it.branch == local.branch }?.let { return it }
                if (byNumber.size == 1) return byNumber[0]
            }
            val title = normalisedTitle(local.title)
            if (title.isNotEmpty()) {
                val byTitle = remote.filter { normalisedTitle(it.title) == title }
                byTitle.firstOrNull { it.branch == local.branch }?.let { return it }
                if (byTitle.size == 1) return byTitle[0]
            }
            return null
        }

        private fun sameChapterTitle(a: ContentChapter, b: ContentChapter): Boolean {
            val ta = normalisedTitle(a.title)
            return ta.isNotEmpty() && ta == normalisedTitle(b.title)
        }

        private fun normalisedTitle(title: String?): String = title.orEmpty()
            .lowercase()
            .replace(Regex("[^a-z0-9]+"), " ")
            .trim()

        /**
         * Chapter numbers named in the local title / file name, most explicit first:
         * "chapter 171", "ch. 171.5", "#171", then any bare number in the name.
         */
        private fun parsedChapterNumbers(chapter: ContentChapter): List<Float> {
            val name = runCatching {
                java.net.URLDecoder.decode(chapter.url, "UTF-8")
            }.getOrDefault(chapter.url)
                .substringAfterLast('/')
                .substringBefore('#')
                .replace(Regex("(?i)\\\\.(cbz|zip|rar|7z|pdf|epub)$"), "")
            val text = listOfNotNull(chapter.title, name).joinToString(" ")
            val explicit = Regex(
                "(?i)(?:chapter|chap|ch|episode|ep|#)\\\\s*\\\\.?\\\\s*(\\\\d+(?:\\\\.\\\\d+)?)",
            ).findAll(text).mapNotNull { it.groupValues[1].toFloatOrNull() }.toList()
            if (explicit.isNotEmpty()) return explicit.distinct()
            return Regex("(\\\\d+(?:\\\\.\\\\d+)?)").findAll(text)
                .mapNotNull { it.groupValues[1].toFloatOrNull() }
                .filter { it > 0f }
                .toList()
                .distinct()
        }
    }
""")

# ------------------------------------------------------------- ChaptersLoader
rep(LOADER, """    /** Each chapter's remote identity, for when its downloaded files are gone. */
    private val remoteChapters = LongSparseArray<ContentChapter>()""",
    """    /** Each chapter's remote identity, for when its downloaded files are gone. */
    private val remoteChapters = LongSparseArray<ContentChapter>()

    /** Latest details, so a missing twin can be rebuilt from the source on demand. */
    @Volatile
    private var detailsRef: ContentDetails? = null""")

rep(LOADER, """        mangaId = manga.id
        chapters.clear()
        remoteChapters.clear()
        manga.allChapters.forEach {
            chapters.put(it.id, it)
            manga.remoteChapter(it.id)?.let { remote -> remoteChapters.put(it.id, remote) }
        }""",
    """        mangaId = manga.id
        detailsRef = manga
        chapters.clear()
        remoteChapters.clear()
        manga.allChapters.forEach {
            chapters.put(it.id, it)
            // A downloaded chapter's id is a local path hash, not the source id:
            // its twin is matched by chapter number/title, not by id alone.
            manga.remoteChapterFor(it)?.let { remote -> remoteChapters.put(it.id, remote) }
        }""")

rep(LOADER, """    private suspend fun loadRemoteChapter(chapter: ContentChapter): List<ContentPage>? {
        val remote = remoteChapters[chapter.id]
            ?: chapter.takeIf { !it.source.isLocal && !it.isLocalPageSource() }
            ?: return null
        val repo = mangaRepositoryFactory.create(remote.source)
        var stored = readPageList(remote)?.takeIf { !it.hasMissingLocalPages() }
        if (stored == null) {
            // Whatever was remembered for this chapter pointed at deleted files.
            runCatching { pageListFile(remote.id).delete() }
        }""",
    """    private suspend fun loadRemoteChapter(chapter: ContentChapter): List<ContentPage>? {
        val remote = resolveRemoteChapter(chapter) ?: run {
            record(
                "no remote twin chapter=${chapter.id} number=${chapter.number} " +
                    "title=${chapter.title} source=${chapter.source.name}",
            )
            return null
        }
        record(
            "remote twin chapter=${chapter.id} -> remote=${remote.id} " +
                "number=${remote.number} source=${remote.source.name} url=${remote.url}",
        )
        val repo = mangaRepositoryFactory.create(remote.source)
        // The list may have been remembered under the local id or the remote id.
        var stored = (readPageList(remote) ?: readPageList(chapter))
            ?.takeIf { !it.hasMissingLocalPages() }
        if (stored == null) {
            // Whatever was remembered for this chapter pointed at deleted files.
            runCatching { pageListFile(remote.id).delete() }
            runCatching { pageListFile(chapter.id).delete() }
        }""")

rep(LOADER, """            var fetched = fetchPages(repo, remote)
            if (fetched != null && (fetched.isEmpty() || fetched.hasMissingLocalPages())) {
                // The repository answered from a cache built while the download existed.
                (repo as? org.skepsun.kototoro.core.parser.CachingContentRepository)?.invalidateCache()
                fetched = fetchPages(repo, remote)
            }""",
    """            var fetched = fetchPages(repo, remote)
            if (fetched != null && (fetched.isEmpty() || fetched.hasMissingLocalPages())) {
                // The repository answered from a cache built while the download existed.
                (repo as? org.skepsun.kototoro.core.parser.CachingContentRepository)?.invalidateCache()
                fetched = fetchPages(repo, remote)
            }
            if (fetched.isNullOrEmpty() && stored == null) {
                // A slow source (extension cold start) gets one longer turn before
                // the reader gives up on a chapter that exists online.
                record("page list retry chapter=${remote.id}")
                fetched = fetchPages(repo, remote, PAGE_LIST_RETRY_TIMEOUT_MS)
            }""")

rep(LOADER, """    private suspend fun fetchPages(
        repo: ContentRepository,
        chapter: ContentChapter,
    ): List<ContentPage>? = try {
        kotlinx.coroutines.withTimeoutOrNull(PAGE_LIST_TIMEOUT_MS) {
            repo.getPages(chapter)
        }""",
    """    /**
     * The chapter as its source knows it: the twin matched at init, the chapter itself
     * when it already is remote, or a twin rebuilt from a fresh chapter list fetched
     * from the manga's actual source (snapshot/stale details may not carry one).
     */
    private suspend fun resolveRemoteChapter(chapter: ContentChapter): ContentChapter? {
        remoteChapters[chapter.id]?.let { return it }
        chapter.takeIf { !it.source.isLocal && !it.isLocalPageSource() }?.let { return it }
        val details = detailsRef ?: return null
        details.remoteChapterFor(chapter)?.let { twin ->
            remoteChapters.put(chapter.id, twin)
            return twin
        }
        val manga = details.remoteManga() ?: run {
            record("local-only title, no source to fall back to chapter=${chapter.id}")
            return null
        }
        val repo = mangaRepositoryFactory.create(manga.source)
        for (mode in listOf(
            ContentRepository.DetailsFetchMode.CHAPTERS_REFRESH,
            ContentRepository.DetailsFetchMode.FORCE_REFRESH,
        )) {
            val fresh = try {
                kotlinx.coroutines.withTimeoutOrNull(DETAILS_TIMEOUT_MS) {
                    repo.getDetails(manga, mode)
                }
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                record(
                    "fresh chapter list failed mode=$mode: " +
                        (e.message ?: e::class.java.simpleName),
                )
                null
            }
            val twin = fresh?.chapters?.let { ContentDetails.matchRemoteChapter(chapter, it) }
            record(
                "fresh chapter list mode=$mode chapters=${fresh?.chapters?.size} " +
                    "twin=${twin?.id}",
            )
            if (twin != null) {
                remoteChapters.put(chapter.id, twin)
                return twin
            }
        }
        return null
    }

    private fun record(message: String) {
        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(message)
    }

    private suspend fun fetchPages(
        repo: ContentRepository,
        chapter: ContentChapter,
        timeoutMs: Long = PAGE_LIST_TIMEOUT_MS,
    ): List<ContentPage>? = try {
        kotlinx.coroutines.withTimeoutOrNull(timeoutMs) {
            repo.getPages(chapter)
        }""")

rep(LOADER, """        /** A page list the source cannot answer in this long is a page list we do without. */
        const val PAGE_LIST_TIMEOUT_MS = 15_000L""",
    """        /** A page list the source cannot answer in this long is a page list we do without. */
        const val PAGE_LIST_TIMEOUT_MS = 15_000L

        /** Second, longer turn when there is no stored list to fall back on. */
        const val PAGE_LIST_RETRY_TIMEOUT_MS = 45_000L

        /** Fresh chapter list from the source, to rebuild a deleted chapter's twin. */
        const val DETAILS_TIMEOUT_MS = 30_000L""")

# ------------------------------------------------------------------ version
rep(GRADLE, 'versionCode = 1339', 'versionCode = 1340')

need(DETAILS, 'fun remoteChapterFor')
need(DETAILS, 'fun matchRemoteChapter')
need(DETAILS, 'parsedChapterNumbers')
need(LOADER, 'resolveRemoteChapter')
need(LOADER, 'CHAPTERS_REFRESH')
need(GRADLE, 'versionCode = 1340')
print('r54 applied')

# ------------------------------------------------- delete-translation icon
# Ahmed: selection toolbar showed two identical trash icons (delete download
# + delete translation). Give delete-translation its own glyph: the translate
# mark with a small trash badge, same 24dp size/touch target, so it cannot be
# confused with plain delete or with the translate action itself.
DOCK = BASE + 'details/ui/compose/DetailsDock.kt'
ICON = 'app/src/main/res/drawable/ic_delete_translation.xml'
STRINGS = 'app/src/main/res/values/strings.xml'
STRINGS_AR = 'app/src/main/res/values-ar/strings.xml'

write(ICON, """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24"
    android:tint="?attr/colorControlNormal">
    <!-- translate glyph, shrunk to leave room for the badge -->
    <group
        android:scaleX="0.72"
        android:scaleY="0.72">
        <path
            android:fillColor="@android:color/white"
            android:pathData="M12.87,15.07l-2.54,-2.51 0.03,-0.03c1.74,-1.94 2.98,-4.17 3.71,-6.53L17,6V4h-7V2H8v2H1v1.99h11.17C11.5,7.92 10.44,9.75 9,11.35 8.07,10.32 7.3,9.19 6.69,8h-2c0.73,1.63 1.73,3.17 2.98,4.56l-5.09,5.02L4,19l5,-5 3.11,3.11 0.76,-2.04zM18.5,10h-2L12,22h2l1.12,-3h4.75L21,22h2l-4.5,-12zM16.88,17l1.62,-4.33L20.12,17h-3.24z" />
    </group>
    <!-- trash badge, bottom end corner -->
    <group
        android:translateX="10"
        android:translateY="10.2"
        android:scaleX="0.6"
        android:scaleY="0.6">
        <path
            android:fillColor="@android:color/white"
            android:pathData="M9,3V4H4V6H5V19A2,2 0 0,0 7,21H17A2,2 0 0,0 19,19V6H20V4H15V3H9M7,6H17V19H7V6M9,8V17H11V8H9M13,8V17H15V8H13Z" />
    </group>
</vector>
""")

# Selection toolbar: clear-translation gets the new glyph (was ic_delete,
# identical to delete-download beside it).
rep(DOCK, """                if (state.canClearTranslation) {
                    ChapterSelectionActionButton(onClick = state.onClearTranslation) {
                        Icon(
                            painter = rememberSafePainter(R.drawable.ic_delete),
                            contentDescription = stringResource(R.string.clear_chapter_translation),
                        )
                    }
                }""",
    """                if (state.canClearTranslation) {
                    ChapterSelectionActionButton(onClick = state.onClearTranslation) {
                        Icon(
                            painter = rememberSafePainter(R.drawable.ic_delete_translation),
                            contentDescription = stringResource(R.string.clear_chapter_translation),
                        )
                    }
                }""")

# Overflow menu entry for the same action: same distinct glyph.
rep(DOCK, """                                CompactDropdownMenuItem(
                                    text = { Text(stringResource(R.string.clear_chapter_translation)) },
                                    leadingIcon = {
                                        Icon(
                                            painter = rememberSafePainter(R.drawable.ic_delete),
                                            contentDescription = null,
                                        )
                                    },""",
    """                                CompactDropdownMenuItem(
                                    text = { Text(stringResource(R.string.clear_chapter_translation)) },
                                    leadingIcon = {
                                        Icon(
                                            painter = rememberSafePainter(R.drawable.ic_delete_translation),
                                            contentDescription = null,
                                        )
                                    },""")

# Accessible names say which delete is which.
rep(DOCK, """                if (state.canDelete) {
                    ChapterSelectionActionButton(onClick = state.onDelete) {
                        Icon(
                            painter = rememberSafePainter(R.drawable.ic_delete),
                            contentDescription = stringResource(R.string.delete),
                        )
                    }
                }""",
    """                if (state.canDelete) {
                    ChapterSelectionActionButton(onClick = state.onDelete) {
                        Icon(
                            painter = rememberSafePainter(R.drawable.ic_delete),
                            contentDescription = stringResource(R.string.delete_download),
                        )
                    }
                }""")

rep(STRINGS, '<string name="clear_chapter_translation">Clear translation</string>',
    '<string name="clear_chapter_translation">Delete translation</string>\n'
    '    <string name="delete_download">Delete download</string>')
rep(STRINGS_AR, '<string name="cancel_translation">إلغاء الترجمة</string>',
    '<string name="clear_chapter_translation">حذف الترجمة</string>\n'
    '    <string name="delete_download">حذف التنزيل</string>\n'
    '    <string name="cancel_translation">إلغاء الترجمة</string>')

need(DOCK, 'R.drawable.ic_delete_translation')
need(STRINGS, 'Delete translation')
need(STRINGS, 'Delete download')
need(ICON, 'ic_delete_translation'.replace('ic_delete_translation', 'translate glyph'))
print('r54 delete-translation icon applied')
