#!/usr/bin/env python3
"""KoTo Lite r43: opening a manhwa no longer waits on the download folder.

The details screen asked the local library for a saved copy before it asked the
source for anything, and on a miss that lookup scanned every storage root and
parsed every title in it (findSavedContent's slow path), with a full local-index
rebuild possible on top (LocalContentIndex.get -> updateIfRequired). For a title
that is not downloaded that scan always misses, so every open paid it in full,
in series, before the network request even started: seconds on "Loading
chapters from ..." while the same source answered the original app in about a
second. The translated-badge prime() also statted one marker file per chapter
synchronously on the main thread when the chapter list appeared.

Now the saved-copy lookup runs beside the source fetch, fast paths only (the
local index and the by-name folder lookup, which cover downloaded titles), the
screen waits on it for at most two seconds and takes a late answer as a second
emit, and prime() runs on the IO scope like reconcile() already did. Each load
also records where its time went (saved-copy lookup, stored snapshot, source
fetch, snapshot write) in the translation trail, so a slow open can be read
back instead of guessed at.
"""
import sys

USE_CASE = 'app/src/main/kotlin/org/skepsun/kototoro/details/domain/DetailsLoadUseCase.kt'
LOCAL_REPO = 'app/src/main/kotlin/org/skepsun/kototoro/local/data/LocalMangaRepository.kt'
STATUS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/ChapterTranslationStatus.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r43: ' + message)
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


need(USE_CASE, 'REFRESH_TIMEOUT_MS')
need(LOCAL_REPO, 'suspend fun findSavedContent(')
need(STATUS, 'fun prime(context: Context, chapterIds: Collection<Long>)')

# --------------------------------- 1. the saved-copy lookup gets a fast-paths-only mode

rep(
    LOCAL_REPO,
    '''    suspend fun findSavedContent(remoteContent: Content, withDetails: Boolean = true): LocalContent? = runCatchingCancellable {
        // very fast path: already indexed, so nothing is written back. Re-indexing the hit stored it
        // under the remote row (the File parse keeps the remote url), adding a duplicate library entry.
        localContentIndex.get(remoteContent.id, withDetails)?.let { cached ->
            return cached
        }
        // fast path
        findParser(remoteContent)?.let {
            return it.getContent(withDetails)
        }
        // slow path
''',
    '''    suspend fun findSavedContent(
        remoteContent: Content,
        withDetails: Boolean = true,
        allowSlowScan: Boolean = true,
    ): LocalContent? = runCatchingCancellable {
        // very fast path: already indexed, so nothing is written back. Re-indexing the hit stored it
        // under the remote row (the File parse keeps the remote url), adding a duplicate library entry.
        val indexed = if (allowSlowScan) {
            localContentIndex.get(remoteContent.id, withDetails)
        } else {
            // Opening a details screen must never trigger a full local-index rebuild:
            // read the index as it stands and let the local list rebuild it.
            localContentIndex.getIndexed(remoteContent.id, withDetails)
        }
        indexed?.let { cached ->
            return cached
        }
        // fast path
        findParser(remoteContent)?.let {
            return it.getContent(withDetails)
        }
        if (!allowSlowScan) {
            // The index and the by-name lookup cover downloaded titles. Scanning every
            // storage root and parsing every title in it, on every details open, for a
            // title that is not downloaded, is what made chapter lists take seconds.
            return null
        }
        // slow path
''',
)

# --------------------------------- 2. details: local lookup and source fetch side by side

rep(
    USE_CASE,
    '''    ) = coroutineScope {
        val localContent = savedContent ?: localContentRepository.findSavedContent(manga, withDetails = true)
        val cachedStoredContent = if (!force && manga.id != 0L) {
            mangaDataRepository.findContentById(manga.id, withChapters = true)
        } else {
            null
        }
''',
    '''    ) = coroutineScope {
        val loadStartMs = SystemClock.elapsedRealtime()
        // The saved-copy lookup used to finish before the source was even asked, so a
        // slow download folder stood in series in front of the network request. It now
        // runs beside the fetch, fast paths only, and the screen waits on it briefly.
        val localDeferred = async {
            val localStartMs = SystemClock.elapsedRealtime()
            val found = savedContent ?: localContentRepository.findSavedContent(
                manga,
                withDetails = true,
                allowSlowScan = false,
            )
            found to (SystemClock.elapsedRealtime() - localStartMs)
        }
        val cachedStartMs = SystemClock.elapsedRealtime()
        val cachedStoredContent = if (!force && manga.id != 0L) {
            mangaDataRepository.findContentById(manga.id, withChapters = true)
        } else {
            null
        }
        val cachedMs = SystemClock.elapsedRealtime() - cachedStartMs
''',
)

rep(
    USE_CASE,
    '''        val isOfflineOrRestricted = !force && networkState.isOfflineOrRestricted()
        val skipNetworkLoad = !force && (isOfflineOrRestricted || hasCachedDetails)
        val hasAlternativeCover =''',
    '''        val isOfflineOrRestricted = !force && networkState.isOfflineOrRestricted()
        val skipNetworkLoad = !force && (isOfflineOrRestricted || hasCachedDetails)
        // Ask the source now, while the saved-copy lookup is still running: the two
        // waits overlap instead of adding up. A stored chapter list needs no fetch.
        var remoteMs = -1L
        val remoteDeferred = if (hasCachedDetails) {
            null
        } else {
            async {
                val remoteStartMs = SystemClock.elapsedRealtime()
                getDetails(
                    seed = manga,
                    force = force,
                    hasCoverOverride = override?.coverUrl?.takeIfUsableImageUri() != null,
                ).also { remoteMs = SystemClock.elapsedRealtime() - remoteStartMs }
            }
        }
        val localResult = withTimeoutOrNull(LOCAL_LOOKUP_CAP_MS) { localDeferred.await() }
        val localContent = localResult?.first
        val localMs = localResult?.second ?: -1L
        val localTimedOut = localResult == null
        val hasAlternativeCover =''',
)

# A stored chapter list goes on screen at once; a late saved copy only adds the
# downloaded marks, as a second emit.
rep(
    USE_CASE,
    '''            } else if (hasCachedDetails) {
                val cachedDetails = expandEpubChaptersIfNeeded(checkNotNull(resolvedCachedStoredContent))
                emit(
                    ContentDetails(
                        manga = cachedDetails,
                        localContent = null,
                        override = override,
                        description = cachedDetails.description?.parseAsHtml(withImages = true),
                        isLoaded = true,
                    ),
                )
                return@coroutineScope
            }
''',
    '''            } else if (hasCachedDetails) {
                val cachedDetails = expandEpubChaptersIfNeeded(checkNotNull(resolvedCachedStoredContent))
                emit(
                    ContentDetails(
                        manga = cachedDetails,
                        localContent = null,
                        override = override,
                        description = cachedDetails.description?.parseAsHtml(withImages = true),
                        isLoaded = true,
                    ),
                )
                recordDetailsTiming(manga, cachedDetails.chapters?.size ?: 0, localMs, cachedMs, 0L, loadStartMs)
                if (localTimedOut) {
                    val lateLocal = withTimeoutOrNull(LOCAL_LATE_CAP_MS) { localDeferred.await() }?.first
                    if (lateLocal != null) {
                        emit(
                            ContentDetails(
                                manga = cachedDetails,
                                localContent = lateLocal,
                                override = override,
                                description = cachedDetails.description?.parseAsHtml(withImages = true),
                                isLoaded = true,
                            ),
                        )
                    } else {
                        localDeferred.cancel()
                    }
                }
                return@coroutineScope
            }
''',
)

# The skip-network emit with a saved copy needs no fetch either.
rep(
    USE_CASE,
    '''                        isLoaded = true,
                    ),
                )
                return@coroutineScope
            } else if (hasCachedDetails) {
''',
    '''                        isLoaded = true,
                    ),
                )
                remoteDeferred?.cancel()
                recordDetailsTiming(
                    manga,
                    (resolvedCachedStoredContent ?: manga).chapters?.size ?: 0,
                    localMs,
                    cachedMs,
                    0L,
                    loadStartMs,
                )
                return@coroutineScope
            } else if (hasCachedDetails) {
''',
)

# The fetch was already started above; do not start it again here.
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
    '''        if (localContent != null) {
''',
)

rep(
    USE_CASE,
    '        val remoteResult = withTimeoutOrNull(REFRESH_TIMEOUT_MS) { remoteDeferred.await() } ?: run {\n'
    '            remoteDeferred.cancel()\n'
    '            if (showedStoredDetails || localContent != null) {\n'
    '                // The stored chapters are already on screen: a slow source ends the refresh, not\n'
    '                // the screen.\n'
    '                return@coroutineScope\n'
    '            }\n',
    '        val remoteResult = withTimeoutOrNull(REFRESH_TIMEOUT_MS) { checkNotNull(remoteDeferred).await() } ?: run {\n'
    '            remoteDeferred?.cancel()\n'
    '            if (showedStoredDetails || localContent != null) {\n'
    '                // The stored chapters are already on screen: a slow source ends the refresh, not\n'
    '                // the screen.\n'
    '                localDeferred.cancel()\n'
    '                return@coroutineScope\n'
    '            }\n',
)

# Time the snapshot write, record the whole load, and take a late saved copy.
rep(
    USE_CASE,
    '''        if (remoteDetails != null) {
            val storedDetails = mangaDataRepository.updateContentSnapshot(remoteDetails)
''',
    '''        if (remoteDetails != null) {
            val snapshotStartMs = SystemClock.elapsedRealtime()
            val storedDetails = mangaDataRepository.updateContentSnapshot(remoteDetails)
            val snapshotMs = SystemClock.elapsedRealtime() - snapshotStartMs
''',
)

rep(
    USE_CASE,
    '''                    isLoaded = true,
                ),
            )
        } else if (localContent != null) {
            // Network failed but we have local content — mark as loaded with local data
''',
    '''                    isLoaded = true,
                ),
            )
            recordDetailsTiming(
                manga,
                storedDetails.chapters?.size ?: 0,
                localMs,
                cachedMs,
                remoteMs,
                loadStartMs,
                snapshotMs,
            )
            if (localTimedOut) {
                val lateLocal = withTimeoutOrNull(LOCAL_LATE_CAP_MS) { localDeferred.await() }?.first
                if (lateLocal != null) {
                    emit(
                        ContentDetails(
                            manga = storedDetails,
                            localContent = lateLocal,
                            override = override,
                            description = (storedDetails.description
                                ?: lateLocal.manga.description)?.parseAsHtml(withImages = true),
                            isLoaded = true,
                        ),
                    )
                } else {
                    localDeferred.cancel()
                }
            }
        } else if (localContent != null) {
            // Network failed but we have local content — mark as loaded with local data
''',
)

# Caps and the timing line itself.
rep(
    USE_CASE,
    '/** How long a refresh may hold the details flow before the stored snapshot is left on screen. */\n'
    'private const val REFRESH_TIMEOUT_MS = 15_000L\n',
    '/** How long a refresh may hold the details flow before the stored snapshot is left on screen. */\n'
    'private const val REFRESH_TIMEOUT_MS = 15_000L\n'
    '\n'
    '/** How long opening a title waits on the saved-copy lookup before drawing without it. */\n'
    'private const val LOCAL_LOOKUP_CAP_MS = 2_000L\n'
    '\n'
    '/** How long a late saved copy may still arrive and add its downloaded marks. */\n'
    'private const val LOCAL_LATE_CAP_MS = 5_000L\n'
    '\n'
    '/** Where a details load spent its time, in the log and in the translation trail he can show us. */\n'
    'private fun recordDetailsTiming(\n'
    '    manga: Content,\n'
    '    chapters: Int,\n'
    '    localMs: Long,\n'
    '    cachedMs: Long,\n'
    '    remoteMs: Long,\n'
    '    loadStartMs: Long,\n'
    '    snapshotMs: Long = -1L,\n'
    ') {\n'
    '    val line = "details source=${manga.source.name} chapters=$chapters local=${localMs}ms " +\n'
    '        "cached=${cachedMs}ms remote=${remoteMs}ms snapshot=${snapshotMs}ms " +\n'
    '        "total=${SystemClock.elapsedRealtime() - loadStartMs}ms"\n'
    '    android.util.Log.i(DETAILS_TRACE_TAG, line)\n'
    '    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.timing(line)\n'
    '}\n',
)

# --------------------------------- 3. badge prime off the main thread

rep(
    STATUS,
    '''        val known = state.value
        val missing = chapterIds.filter { it !in known }
        if (missing.isEmpty()) return
        val cache = TranslateCache(context.applicationContext)
        val found = missing.mapNotNull { id ->
            if (!cache.isChapterDone(id)) return@mapNotNull null
            val pages = cache.chapterPageCount(id)
            id to Status(State.DONE, pages, pages)
        }
        if (found.isNotEmpty()) {
            state.value = state.value + found.toMap()
        }
''',
    '''        val known = state.value
        val missing = chapterIds.filter { it !in known }
        if (missing.isEmpty()) return
        // One marker stat per chapter in the folder he picked, synchronously on the
        // main thread, froze the very chapter list it was meant to decorate.
        val appContext = context.applicationContext
        scope.launch {
            val primeStartMs = System.currentTimeMillis()
            val cache = TranslateCache(appContext)
            val found = missing.mapNotNull { id ->
                if (!cache.isChapterDone(id)) return@mapNotNull null
                val pages = cache.chapterPageCount(id)
                id to Status(State.DONE, pages, pages)
            }
            if (found.isNotEmpty()) {
                state.value = state.value + found.toMap()
            }
            TranslateStore.timing(
                "prime chapters=${missing.size} found=${found.size} " +
                    "${System.currentTimeMillis() - primeStartMs}ms",
            )
        }
''',
)

need(LOCAL_REPO, 'allowSlowScan: Boolean = true')
need(USE_CASE, 'LOCAL_LOOKUP_CAP_MS')
need(USE_CASE, 'recordDetailsTiming(')
need(STATUS, 'prime chapters=')

rep(GRADLE, '\t\tversionCode = 1328', '\t\tversionCode = 1329')

print('r43: details load no longer waits on the download folder, versionCode 1329')
