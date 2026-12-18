#!/usr/bin/env python3
"""KoTo Lite r30: the same app on the upstream Kototoro 2.6.7 base.

Upstream 2.6.6 and 2.6.7 added files and call sites that reach into the subsystems KoTo Lite
removes: the Cloudstream runtime, Google Drive sync, the video download index and the novel
reader. This step deletes what those two releases added inside the removed areas and takes the
new references back out of the files that stayed. Nothing is added on top of the app he has.
"""
import os
import sys

APP = 'app/src/main/kotlin/org/skepsun/kototoro'
CORE_LIB = 'core-library/src/commonMain/kotlin/org/skepsun/kototoro/core/library'
GRADLE = 'app/build.gradle'
SETTINGS = APP + '/reader/mangatranslate/TranslateSettings.kt'
CACHE = APP + '/reader/mangatranslate/TranslateCache.kt'
ACTIVITY = APP + '/reader/mangatranslate/TranslateSettingsActivity.kt'
DB = 'core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/MangaDatabase.kt'
BACKUP = APP + '/backups/data/BackupRepository.kt'
LIB_BACKUP = CORE_LIB + '/LibraryBackup.kt'
RESUME = APP + '/main/domain/ReadingResumeAvailability.kt'
SOURCE_UI = APP + '/core/ui/compose/ContentSourceUi.kt'
HEADER = APP + '/details/ui/compose/DetailsHeader.kt'


def die(message):
    print('r30: ' + message)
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
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:80], found))
    write(path, text.replace(old, new))


def rm(path):
    if not os.path.isfile(path):
        die('missing file ' + path)
    os.remove(path)


def need(path, needle):
    if needle not in read(path):
        die('%s: missing %r' % (path, needle))


# --- 1. what 2.6.6 and 2.6.7 added inside the removed areas -------------------------------
rm(APP + '/reader/novel/compose/NovelBookStructure.kt')
rm(APP + '/reader/novel/compose/NovelBookStructureProjection.kt')
rm(CORE_LIB + '/LibraryTrackingDriveSync.kt')
# The video player layout arrived with 2.6.6 and points at the player's own attributes, which
# went with the player. Nothing left in this build inflates it.
rm('app/src/main/res/layout/video_player_view_texture.xml')

# --- 2. Google Drive sync: no tracking bindings in a backup that has no Drive sync --------
rep(BACKUP, 'import org.skepsun.kototoro.core.library.applyBackupTrackingBindings\n', '')
rep(BACKUP, 'import org.skepsun.kototoro.core.library.dumpDriveTrackingBindings\n', '')
rep(BACKUP, 'import org.skepsun.kototoro.sync.google.data.model.SyncTrackingBinding\n', '')
rep(BACKUP,
    '''                BackupSection.TRACKING_BINDINGS -> {
                    val bindings = database.withTransaction { database.dumpDriveTrackingBindings() }
                    if (bindings.isNotEmpty()) {
                        output.writeJsonArray(
                            section = BackupSection.TRACKING_BINDINGS,
                            data = bindings.asFlow(),
                            serializer = SyncTrackingBinding.serializer(),
                        )
                    }
                }

''', '                BackupSection.TRACKING_BINDINGS -> Unit\n\n')
rep(BACKUP,
    '''                val portableTracking = BackupSection.TRACKING_BINDINGS in restoredSections
''',
    '''                val portableTracking = false
''')
rep(BACKUP,
    '''                    // Always merge explicit links and unlinks, including in snapshot-replace mode.
                    // An absent section in a legacy ZIP never clears local tracking state.
                    BackupSection.TRACKING_BINDINGS -> sectionInput
                        .readJsonArray(SyncTrackingBinding.serializer())
                        .chunked(RESTORE_TRANSACTION_BATCH_SIZE)
                        .restoreToDb("TRACKING_BINDINGS", batchSize = 1) { rows ->
                            applyBackupTrackingBindings(rows)
                        }

''',
    '''                    BackupSection.TRACKING_BINDINGS -> CompositeResult.EMPTY

''')

rep(LIB_BACKUP, 'import org.skepsun.kototoro.sync.google.data.model.SyncTrackingBinding\n', '')
rep(LIB_BACKUP,
    '''            val bindings = database.dumpDriveTrackingBindings()
            if (bindings.isNotEmpty()) {
                write(output, BackupSection.TRACKING_BINDINGS, bindings.asFlow(), SyncTrackingBinding.serializer())
            }
''', '')
rep(LIB_BACKUP,
    '''            val trackingRows = ArrayList<SyncTrackingBinding>(TRACKING_BINDINGS_BATCH_SIZE)
            archive.rows(BackupSection.TRACKING_BINDINGS, SyncTrackingBinding.serializer()) { row ->
                trackingRows.add(row)
                if (trackingRows.size >= TRACKING_BINDINGS_BATCH_SIZE) {
                    database.applyBackupTrackingBindings(trackingRows)
                    trackingRows.clear()
                }
                restored++
            }
            database.applyBackupTrackingBindings(trackingRows)
''', '')
rep(LIB_BACKUP, '            count(BackupSection.TRACKING_BINDINGS, SyncTrackingBinding.serializer())\n', '')

# --- 3. offline resume: no video download index in a build with no video player -----------
rep(RESUME, 'import org.skepsun.kototoro.video.data.VideoDownloadIndex\n', '')
rep(RESUME, '    private val videoIndex: VideoDownloadIndex,\n', '')
rep(RESUME,
    '''                videoIndex.changes.filter { it == content.id }.map { Unit },
''', '')
rep(RESUME,
    '''            findDownloadedVideo = { id ->
                withContext(Dispatchers.IO) {
                    videoIndex.getUri(content.id, id)?.toString()?.takeIf(::hasReadablePayload)
                }
            },
''',
    '''            findDownloadedVideo = { null },
''')

# --- 4. source chips and the details header: no Cloudstream sources -----------------------
rep(SOURCE_UI, 'import org.skepsun.kototoro.cloudstream.model.CloudstreamSource\n', '')
rep(SOURCE_UI, '    val cloudstreamSources: Map<String, CloudstreamSource>,\n', '')
rep(SOURCE_UI,
    '''    val cloudstreamSources by entryPoint.cloudstreamRuntimeManager().sources.collectAsStateWithLifecycle()
    val cloudstreamSourcesByName = remember(cloudstreamSources) {
        cloudstreamSources.associateBy { it.name }
    }
''', '')
rep(SOURCE_UI,
    '''        cloudstreamSourcesByName,
''', '')
rep(SOURCE_UI,
    '''            cloudstreamSources = cloudstreamSourcesByName,
''', '')
rep(SOURCE_UI,
    '''    if (name.startsWith("CLOUDSTREAM_") && sharedSnapshot != null) {
        return sharedSnapshot.cloudstreamSources[name] ?: source
    }
''', '')

# --- 4b. 2.6.7 moved two pager helpers into AdvancedPagerFrame.kt; the merge kept the old copy --
PAGER_ANIMATION = 'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderPageAnimation.kt'
rep(PAGER_ANIMATION,
    '''
fun resolveAdvancedNavigationProgress(
    anchorPage: Int,
    currentPage: Int,
    currentPageOffsetFraction: Float,
): Float = ((currentPage - anchorPage) + currentPageOffsetFraction).coerceIn(-1f, 1f)

fun resolveAdvancedAnimationAnchor(
    anchorPage: Int,
    currentPage: Int,
    currentPageOffsetFraction: Float,
    isScrollInProgress: Boolean,
): Int {
    if (currentPage == anchorPage) return anchorPage
    if (abs(currentPageOffsetFraction) < COVER_PAGE_EPSILON) return currentPage
    if (!isScrollInProgress) return anchorPage

    val unboundedProgress = (currentPage - anchorPage) + currentPageOffsetFraction
    return if (abs(unboundedProgress) > 1f + COVER_PAGE_EPSILON) {
        // A new navigation started before the previous Pager animation became
        // idle. Commit the completed adjacent page as the next animation anchor.
        currentPage
    } else {
        anchorPage
    }
}
''', '')

rep(HEADER, 'import org.skepsun.kototoro.cloudstream.model.CloudstreamSource\n', '')
rep(HEADER, 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamMetadataCodec\n', '')
rep(HEADER,
    '''    val videoSourceMetadata = remember(renderCinemaHero, content?.source, content?.sourceData) {
        content?.takeIf { renderCinemaHero && it.source is CloudstreamSource }
            ?.let { CloudstreamMetadataCodec.decodeContent(it.sourceData) }
    }
''',
    '''    val videoSourceMetadata: HeaderVideoMetadata? = null
''')
text = read(HEADER).rstrip('\n')
write(HEADER, text + '\n\nprivate data class HeaderVideoMetadata(val year: Int?, val durationMinutes: Int?)\n')

# --- 4c. the merge left a duplicated body in the local index and kept two video call sites ---
LOCAL_INDEX = APP + '/local/data/index/LocalMangaIndex.kt'
rep(LOCAL_INDEX,
'        return runCatchingCancellable {\n            val uri = path.toUri()\n            if (uri.scheme == null) {\n                val dir = File(path)\n                val novel = localNovelRepositoryProvider.get().getLocalNovel(dir, withDetails)\n                if (novel != null) return@runCatchingCancellable novel\n                LocalContentParser(dir).getContent(withDetails)\n            } else {\n                // A downloaded folder keeps the remote url in its manga, so the indexed path is the location.\n                (localContentRepositoryProvider.get().getLinkedVideoDirectoryContent(uri, withDetails)\n                    ?: LocalContentParser(uri).getContent(withDetails)).copy(storageUri = uri)\n            }\n        }.onFailure {\n            it.printStackTraceDebug()\n        }.getOrNull()?.let { content ->\n            if (content.manga.id == mangaId) content else content.copy(manga = content.manga.copy(id = mangaId))\n        }\n        if (path == null) {\n            return null\n        }\n    return runCatchingCancellable {\n        val uri = path.toUri()\n        if (uri.scheme == null) {\n            val dir = File(path)\n            LocalContentParser(dir).getContent(withDetails)\n        } else {\n            // A downloaded folder keeps the remote url in its manga, so the indexed path is the location.\n            LocalContentParser(uri).getContent(withDetails).copy(storageUri = uri)\n        }\n    }.onFailure {\n        it.printStackTraceDebug()\n    }.getOrNull()\n}\n',
'        return runCatchingCancellable {\n            val uri = path.toUri()\n            if (uri.scheme == null) {\n                val dir = File(path)\n                LocalContentParser(dir).getContent(withDetails)\n            } else {\n                // A downloaded folder keeps the remote url in its manga, so the indexed path is the location.\n                LocalContentParser(uri).getContent(withDetails).copy(storageUri = uri)\n            }\n        }.onFailure {\n            it.printStackTraceDebug()\n        }.getOrNull()\n}\n')

rep(APP + '/details/domain/LocalChapterStatsResolver.kt',
    '''        val isVideo = chapter.isVideo()
        val statsUrl = if (isVideo) videoStatsUri ?: chapter.url else chapter.url
''',
    '''        val statsUrl = chapter.url
''')

rep(APP + '/main/ui/MainActivity.kt',
    '''        if (localVideoUrl != null) {
            // History cards don't carry episode lists. Open the indexed file directly,
            // without requiring a remote details request before starting the player.
            router.openVideo(localVideoUrl, manga = content, state = state)
        } else {
            router.openReader(manga = content, state = state, contentTypeOverride = contentType)
        }
''',
    '''        router.openReader(manga = content, state = state, contentTypeOverride = contentType)
''')

# --- 5. the base really is 2.6.7 and the app he has is still in place ---------------------
assert any(f'DATABASE_VERSION = {v}' in read(DB) for v in (93,94)), 'database version unexpected'
need(SETTINGS, 'translate_storage_path')
need(CACHE, 'fun relocateTo(target: File): Int')
need(ACTIVITY, 'مكان ملفات الترجمة')
need(ACTIVITY, 'pickStorageFolder')

# --- 6. versionCode 1315 (r29) -> 1316 ---------------------------------------------------
rep(GRADLE, '\t\tversionCode = 1315', '\t\tversionCode = 1316')

print('r30: rebuilt on upstream 2.6.7, versionCode 1316')
