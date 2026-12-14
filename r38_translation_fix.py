#!/usr/bin/env python3
"""KoTo Lite r38: a screen never waits on a dead link.

The details screen only used its stored snapshot when that snapshot had a description, and it only
treated itself as offline when traffic was restricted; a phone with mobile data on and no internet
behind it counted as online. So opening a title asked the source and sat on the placeholder until
the request died. Now a stored chapter list is enough to draw the screen, offline means offline, the
stored snapshot goes on screen before any refresh, the refresh is capped at fifteen seconds, and a
chapter's page list is remembered so a chapter opens without the source.
"""
import re
import sys

PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
USE_CASE = 'app/src/main/kotlin/org/skepsun/kototoro/details/domain/DetailsLoadUseCase.kt'
NETWORK = 'app/src/main/kotlin/org/skepsun/kototoro/core/os/NetworkState.kt'
LOADER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/domain/ChaptersLoader.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r38: ' + message)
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


# 1. a stored chapter list is enough to draw the screen
rep(
    USE_CASE,
    '''internal fun Content.hasCompleteDetailsSnapshot(): Boolean {
    return !chapters.isNullOrEmpty() && description != null
}
''',
    '''internal fun Content.hasCompleteDetailsSnapshot(): Boolean {
    // A stored chapter list is enough to draw the screen. Requiring a description sent every title
    // whose source has none to the network on every open, and offline that meant sitting out the
    // request timeout before the chapters could be shown.
    return !chapters.isNullOrEmpty()
}
''',
)

# 2. offline means offline, not "traffic restricted"
rep(
    NETWORK,
    '    fun isOfflineOrRestricted() = !allowAutomaticTraffic || isRestricted()\n',
    '''    /**
     * No usable link, or traffic that has to be treated as offline. A default network that exists
     * but does not reach the internet (mobile data with nothing behind it) used to count as online,
     * which sent screens to the source to sit out a timeout instead of drawing what was stored.
     */
    fun isOfflineOrRestricted() = !isValidated || isRestricted()
''',
)

# 3. the stored snapshot goes on screen first, and the refresh is capped
rep(
    USE_CASE,
    '''        val remoteDeferred = async {
            getDetails(
                seed = manga,
                force = force,
                hasCoverOverride = override?.coverUrl?.takeIfUsableImageUri() != null,
            )
        }
        if (localContent != null) {
''',
    '''        // Whatever is stored goes on screen before the source is asked for anything: a dead link
        // must never hold the chapter list behind a socket.
        var showedStoredDetails = false
        if (!skipNetworkLoad) {
            val cached = resolvedCachedStoredContent
            if (cached != null && !cached.chapters.isNullOrEmpty()) {
                emit(
                    ContentDetails(
                        manga = expandEpubChaptersIfNeeded(cached),
                        localContent = localContent,
                        override = override,
                        description = (cached.description
                            ?: localContent?.manga?.description
                            ?: manga.description)?.parseAsHtml(withImages = true),
                        isLoaded = true,
                    ),
                )
                showedStoredDetails = true
            }
        }
        val remoteDeferred = async {
            getDetails(
                seed = manga,
                force = force,
                hasCoverOverride = override?.coverUrl?.takeIfUsableImageUri() != null,
            )
        }
        if (localContent != null) {
''',
)

rep(
    USE_CASE,
    '        val remoteResult = remoteDeferred.await()\n',
    '''        val remoteResult = withTimeoutOrNull(REFRESH_TIMEOUT_MS) { remoteDeferred.await() } ?: run {
            remoteDeferred.cancel()
            if (showedStoredDetails || localContent != null) {
                // The stored chapters are already on screen: a slow source ends the refresh, not
                // the screen.
                return@coroutineScope
            }
            Result.failure(java.io.IOException("details refresh timed out"))
        }
''',
)

rep(
    USE_CASE,
    'private const val DETAILS_TRACE_TAG = "DetailsTrace"\n',
    'private const val DETAILS_TRACE_TAG = "DetailsTrace"\n'
    '\n'
    '/** How long a refresh may hold the details flow before the stored snapshot is left on screen. */\n'
    'private const val REFRESH_TIMEOUT_MS = 15_000L\n',
)

if 'import kotlinx.coroutines.withTimeoutOrNull' not in read(USE_CASE):
    rep(
        USE_CASE,
        'import kotlinx.coroutines.runInterruptible\n',
        'import kotlinx.coroutines.runInterruptible\nimport kotlinx.coroutines.withTimeoutOrNull\n',
    )

# 4. a chapter's page list is remembered, so a chapter opens without the source
rep(
    LOADER,
    '''class ChaptersLoader @Inject constructor(
    private val mangaRepositoryFactory: ContentRepository.Factory,
    private val settings: AppSettings,
) {
''',
    '''class ChaptersLoader @Inject constructor(
    @dagger.hilt.android.qualifiers.ApplicationContext private val context: android.content.Context,
    private val mangaRepositoryFactory: ContentRepository.Factory,
    private val settings: AppSettings,
    private val networkState: org.skepsun.kototoro.core.os.NetworkState,
) {
''',
)

rep(
    LOADER,
    '''            else -> {
                val repo = mangaRepositoryFactory.create(chapter.source)
                val remotePages = repo.getPages(chapter)
''',
    '''            else -> {
                val repo = mangaRepositoryFactory.create(chapter.source)
                val stored = readPageList(chapter)
                // A chapter whose list is already known opens from it: offline there is nothing to
                // ask, online the source gets a short turn before the stored list is used.
                val remotePages = if (networkState.isOfflineOrRestricted() && stored != null) {
                    stored
                } else {
                    val fetched = kotlinx.coroutines.withTimeoutOrNull(PAGE_LIST_TIMEOUT_MS) {
                        repo.getPages(chapter)
                    }
                    when {
                        fetched != null -> fetched.also { writePageList(chapter, it) }
                        stored != null -> stored
                        else -> throw java.io.IOException("chapter page list unavailable")
                    }
                }
''',
)

rep(
    LOADER,
    '''    fun peekChapter(chapterId: Long): ContentChapter? = chapters[chapterId]
''',
    '''    fun peekChapter(chapterId: Long): ContentChapter? = chapters[chapterId]

    private fun pageListFile(chapterId: Long): java.io.File =
        java.io.File(java.io.File(context.filesDir, PAGE_LIST_DIR), "$chapterId.txt")

    /** The page list this chapter had the last time it loaded, so it opens without the source. */
    private fun readPageList(chapter: ContentChapter): List<ContentPage>? {
        val file = pageListFile(chapter.id)
        if (!file.isFile) return null
        return runCatching {
            file.readLines().mapNotNull { line ->
                val parts = line.split('\\t')
                val id = parts.getOrNull(0)?.toLongOrNull() ?: return@mapNotNull null
                val url = parts.getOrNull(1)?.takeIf { it.isNotEmpty() } ?: return@mapNotNull null
                ContentPage(id, url, parts.getOrNull(2)?.takeIf { it.isNotEmpty() }, chapter.source)
            }
        }.getOrNull()?.takeIf { it.isNotEmpty() }
    }

    private fun writePageList(chapter: ContentChapter, pages: List<ContentPage>) {
        // A list that carries per-page request headers is not worth a file: a restored page would
        // lose them and the image would fail to load.
        if (pages.any { it.headers != null }) return
        runCatching {
            val dir = java.io.File(context.filesDir, PAGE_LIST_DIR).apply { mkdirs() }
            java.io.File(dir, "${chapter.id}.txt").writeText(
                pages.joinToString("\\n") { "${it.id}\\t${it.url}\\t${it.preview.orEmpty()}" },
            )
        }
    }

    private companion object {
        const val PAGE_LIST_DIR = "chapter-pages"

        /** A page list the source cannot answer in this long is a page list we do without. */
        const val PAGE_LIST_TIMEOUT_MS = 15_000L
    }
''',
)

need(USE_CASE, 'REFRESH_TIMEOUT_MS')
need(NETWORK, 'fun isOfflineOrRestricted() = !isValidated || isRestricted()')
need(LOADER, 'PAGE_LIST_TIMEOUT_MS')
need(LOADER, 'readPageList(chapter)')

text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1323':
    die('versionCode is %s, expected 1323 from r37' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1324', 1))

print('r38: stored chapters first, offline means offline, page lists remembered, versionCode 1324')
