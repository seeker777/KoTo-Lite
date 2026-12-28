#!/usr/bin/env python3
"""
KoTo Lite: manga-only source reduction.

Runs inside the upstream Kototoro checkout after the lite2nt patch step that
kotolite.yml applies. It removes the video and novel features at source level
(not just from the UI), drops the leftover translation/OCR code and its heavy
dependencies, and ships Arabic + English resources only.

It deliberately does not touch signing, applicationId, app name or icons, so
the build keeps installing over the existing KoTo Lite.
"""
import base64
import gzip
import os
import re
import shutil
import sys
import urllib.request

FORK_REPO = 'Asd12-h/Kotoro-manga-only'
FORK_COMMIT = '459922c2d603c7ff3cd0ca906e47ff0cab6281c4'
RAW = 'https://raw.githubusercontent.com/%s/%s/' % (FORK_REPO, FORK_COMMIT)
LOCAL_CACHE = 'manga-only/files'  # used when the files are vendored in this repo

DELETE_B64 = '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'

# Files whose fork version also removes unrelated features (Discover feed,
# tracker webhooks, search scope, Usagi backup): keep upstream instead.
KEEP = [
    'app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/MainShellScene.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/core/prefs/AppSettings.kt',
    'app/src/main/res/values/strings.xml',
    'app/src/main/res/values-zh/strings.xml',
    'app/src/main/res/values-zh-rCN/strings.xml',
    'app/src/main/res/values-zh-rTW/strings.xml',
    'app/build.gradle',
    'app/src/main/AndroidManifest.xml',
    'app/src/main/res/values/constants.xml',
]

FETCH = [
    ".gitignore",
    "CLAUDE.md",
    "README.md",
    "app/src/main/kotlin/org/skepsun/kototoro/backups/domain/BackupPayloadGuard.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/backups/external/ExternalBackupDecoder.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/AppModule.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/javascript/AndroidLegadoScriptPlatform.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/nav/AppRouter.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/network/HttpClients.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/network/NetworkModule.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/parser/BuiltinContentRepositoryProvider.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/prefs/BackupSettingsFilter.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/prefs/ReaderControl.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/core/ui/glass/GlassSurface.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/domain/DetailsLoadUseCase.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/domain/LocalChapterStatsResolver.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/ChaptersMapper.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsUiState.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsDock.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsHeader.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsHeaderInfoPanel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsPane.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreenScrollable.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsSourceSheets.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/SharedDetailsComponents.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/model/ChapterListItem.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/model/ListModelConversionExt.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/ChaptersPagesViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/bookmarks/compose/BookmarksScreenRoot.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChapterItemCard.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/download/ui/compose/DownloadDialog.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/download/ui/dialog/DownloadDialogViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/download/ui/list/DownloadsViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/download/ui/worker/DownloadWorker.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/explore/data/ContentSourcesRepository.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/explore/ui/compose/ExplorePopularSection.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/explore/ui/compose/ExploreSourcesScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/favourites/domain/library/FavouriteLibrarySnapshotStore.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/filter/data/SavedFiltersRepository.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/history/domain/library/HistoryLibrarySnapshotStore.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/history/ui/HistoryListViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/home/ui/HomeRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/home/ui/compose/HomeScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/list/domain/ListSortOrder.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/list/ui/compose/AppContentListRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/list/ui/compose/ListSortOption.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/data/LocalMangaRepository.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/data/LocalStorageManager.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/data/index/LocalMangaIndex.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/domain/model/LocalManga.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/epub/EpubHtmlText.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/ui/LocalListViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/local/ui/compose/ImportDialog.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/MainActivity.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/MainChromeController.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/KototoroApp.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/KototoroAppTopChrome.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/KototoroSearchOverlay.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/KototoroTopBar.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/SearchFilterSheet.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/TopBarOverrideState.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/main/ui/welcome/WelcomeViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/domain/ChaptersLoader.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/domain/PageLoader.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/image/KototoroImagePipelineAdapter.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderActivity.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderActivityScaffold.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderController.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderOptionsSheet.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderPageComponents.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderScreenRoot.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeSceneHorizontalReader.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeScenePagedReader.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeSceneWebtoonReader.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/remotelist/ui/RemoteListViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/search/domain/SearchFilters.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/search/ui/compose/SearchResultsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/search/ui/multi/SearchViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/AppearanceSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/PlaybackSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/ReaderSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/SettingsActivity.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/SettingsDestination.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/StorageAndNetworkSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/AppearanceSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/BackupsSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/DataCleanupSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/DownloadsSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/PlaybackSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/ReaderSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/ReaderSettingsSearchNavigation.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/SettingsRootSections.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/SpacesSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/compose/TrackerSettingsScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/search/SettingsSearchHelper.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/sources/SourcesSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/sources/SourcesSettingsViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/sources/catalog/SourcesCatalogScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/sources/unified/UnifiedSourcesScreenBody.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/storage/directories/ContentDirectoriesScreen.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/tracker/TrackerSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/tracker/TrackerSettingsViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/userdata/storage/DataCleanupSettingsRoute.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/settings/userdata/storage/DataCleanupSettingsViewModel.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceCatalogRepository.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceRepository.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/space/domain/SpaceModels.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/space/ui/SpaceBrowseScope.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/suggestions/ui/SuggestionsWorker.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/tracker/work/TrackWorker.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/widget/WidgetUi.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/widget/recent/RecentWidgetProvider.kt",
    "app/src/main/kotlin/org/skepsun/kototoro/widget/shelf/ShelfWidgetProvider.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/backups/external/ExternalLibraryImportProgressTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/core/parser/ContentRepositoryFactoryTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/core/ui/glass/GlassSurfacePolicyTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/core/util/ext/PreferencesStoragePolicyTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsPaneGlassPolicyTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/details/ui/pager/ChaptersDeduplicationTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/history/domain/library/HistoryLibraryDeriverTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/list/ui/compose/ListSortOptionTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/local/data/LocalSafEpubParsingTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/reader/domain/ReaderPageEnhancementControllerTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/reader/translate/domain/ReaderPageTranslationGlossaryTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/search/ui/multi/SearchViewModelTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/settings/compose/ReaderSettingsSearchNavigationTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/settings/sources/SourcesSettingsViewModelTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceRepositoryTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceRoutePreferencesRepositoryTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceSessionRepositoryTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/data/TestSpaceCatalogRepository.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/domain/SpaceContentPolicyTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/ui/SpaceBrowseScopeTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/ui/SpaceNavigationSessionViewModelTest.kt",
    "app/src/test/kotlin/org/skepsun/kototoro/space/ui/SpaceResumeViewModelTest.kt",
    "backdrop/UPSTREAM.md",
    "backdrop/src/main/kotlin/com/kyant/backdrop/Backdrop.kt",
    "backdrop/src/main/kotlin/com/kyant/backdrop/DrawBackdropModifier.kt",
    "backdrop/src/main/kotlin/com/kyant/backdrop/backdrops/LayerBackdrop.kt",
    "core-backup/src/commonMain/kotlin/org/skepsun/kototoro/backups/external/ExternalBackupApp.kt",
    "core-backup/src/commonMain/kotlin/org/skepsun/kototoro/backups/external/ExternalBackupDecoding.kt",
    "core-backup/src/commonMain/kotlin/org/skepsun/kototoro/backups/external/ExternalBackupException.kt",
    "core-backup/src/commonMain/kotlin/org/skepsun/kototoro/backups/external/ExternalLibraryImport.kt",
    "core-db/src/commonMain/kotlin/org/skepsun/kototoro/favourites/data/FavouriteCardBaseRow.kt",
    "core-db/src/commonMain/kotlin/org/skepsun/kototoro/favourites/data/FavouriteLibraryReadDao.kt",
    "core-db/src/commonMain/kotlin/org/skepsun/kototoro/history/data/HistoryLibraryReadDao.kt",
    "core-db/src/commonMain/kotlin/org/skepsun/kototoro/history/data/HistoryLibraryRows.kt",
    "core-db/src/jvmTest/kotlin/org/skepsun/kototoro/core/db/MangaDatabaseDaoSmokeTest.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/explore/ui/model/BrowseGroupTab.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/favourites/domain/library/FavouriteLibraryDeriver.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/favourites/domain/library/FavouriteLibrarySnapshot.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/history/domain/library/HistoryLibraryDeriver.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/history/domain/library/HistoryLibrarySnapshot.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/list/domain/ListSortOrder.kt",
    "core-domain/src/commonMain/kotlin/org/skepsun/kototoro/list/domain/ReadingProgress.kt",
    "core-domain/src/jvmTest/kotlin/org/skepsun/kototoro/favourites/domain/library/FavouriteLibraryDeriverTest.kt",
    "core-domain/src/jvmTest/kotlin/org/skepsun/kototoro/list/domain/ReadingProgressTest.kt",
    "core-library/src/commonMain/kotlin/org/skepsun/kototoro/core/library/SourceSuggestions.kt",
    "core-ui/src/commonMain/kotlin/org/skepsun/kototoro/core/ui/chapters/ChapterItemCard.kt",
    "core-ui/src/commonMain/kotlin/org/skepsun/kototoro/core/ui/compose/DetailsTagChips.kt",
    "core-ui/src/commonMain/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderTapGrid.kt",
    "core-ui/src/commonMain/kotlin/org/skepsun/kototoro/reader/ui/compose/design/ReaderChrome.kt",
    "desktop-app/build.gradle",
    "desktop-app/src/main/kotlin/org/skepsun/kototoro/desktop/app/DesktopController.kt",
    "desktop-runtime/src/main/kotlin/org/skepsun/kototoro/desktop/runtime/DesktopSuggestions.kt",
    "desktop-runtime/src/test/kotlin/org/skepsun/kototoro/desktop/runtime/DesktopSuggestionsTest.kt",
    "ios-shared/build.gradle",
    "ios-shared/src/iosMain/kotlin/org/skepsun/kototoro/ios/IosExternalBackup.kt",
    "ios-shared/src/iosMain/kotlin/org/skepsun/kototoro/ios/IosSources.kt",
    "ios-shared/src/iosMain/kotlin/org/skepsun/kototoro/ios/IosSuggestions.kt",
    "ios-shared/src/iosTest/kotlin/org/skepsun/kototoro/ios/IosSuggestionsTest.kt",
    "iosApp/Kototoro/Localizable.xcstrings",
    "iosApp/Kototoro/SuggestionsView.swift",
    "settings.gradle"
]

ADD = [
    'core-domain/src/commonMain/kotlin/org/skepsun/kototoro/core/model/ContentScopePolicy.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/domain/model/LocalReadStatusFilter.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/ui/LocalSortOrderMapping.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/ui/compose/LocalLibraryToolbar.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/explore/data/ContentSourcesRepository.kt',
]

DROP_DEP_TOKENS = [
    'libs.androidx.media3.exoplayer',
    'libs.androidx.media3.ui',
    'libs.androidx.media3.datasource.okhttp',
    'libs.nextlib.media3ext',
    'libs.bytedance.danmaku',
    'libs.mlkit.',
    'libs.onnxruntime',
    'libs.opencv',
    'libs.djl.',
    "files('libs/tokenizer-native",
]

DELETE_ASSETS = [
    'app/src/main/assets/mlkit-google-ocr-models',
    'app/src/main/assets/tflite_langid.tflite.jpg',
    'app/src/main/assets/shaders',
]

MANIFEST_COMPONENTS = [
    r'<activity\s+android:name="org\.skepsun\.kototoro\.reader\.novel\.NovelReaderActivity".*?/>\s*',
    r'<activity\s+android:name="org\.skepsun\.kototoro\.video\.ui\.VideoPlayerActivity".*?/>\s*',
    r'<service\s+android:name="org\.skepsun\.kototoro\.reader\.novel\.tts\.TtsService".*?/>\s*',
]

APP_SETTINGS_PROP = '''    /** Read-status filter of the local library (all / unread / reading / finished). */
    var localReadStatusFilter: LocalReadStatusFilter
        get() = LocalReadStatusFilter.fromName(prefs.getString(KEY_LOCAL_READ_STATUS_FILTER, null))
        set(value) = prefs.edit { putString(KEY_LOCAL_READ_STATUS_FILTER, value.name) }

'''


def die(msg):
    print('manga-only: ERROR ' + msg)
    sys.exit(1)


def read_source(path):
    local = os.path.join(LOCAL_CACHE, path)
    if os.path.exists(local):
        return open(local, 'rb').read()
    url = RAW + path
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read()
    except Exception as exc:  # noqa: BLE001
        die('cannot fetch %s (%s)' % (url, exc))


def write_file(path, data):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode) as f:
        f.write(data)


def patch_text(path, edits, required=True):
    text = open(path, encoding='utf-8').read()
    for old, new in edits:
        if old not in text:
            if required:
                die('anchor missing in %s: %r' % (path, old[:60]))
            continue
        text = text.replace(old, new, 1)
    open(path, 'w', encoding='utf-8').write(text)


def prune_empty_dirs(root):
    for base, dirs, files in os.walk(root, topdown=False):
        if not dirs and not files and base != root:
            try:
                os.rmdir(base)
            except OSError:
                pass


def main():
    if not os.path.exists('app/build.gradle'):
        die('run me from the Kototoro checkout root')

    # 1. delete the video / novel / translation source trees
    deleted = [p for p in gzip.decompress(base64.b64decode(DELETE_B64)).decode().split('\n') if p.strip()]
    gone = 0
    for path in deleted:
        if os.path.exists(path):
            os.remove(path)
            gone += 1
    prune_empty_dirs('app/src')
    print('manga-only: deleted %d of %d source files' % (gone, len(deleted)))

    # 2. bring in the files that had to be edited to compile without that code
    written = 0
    for path in FETCH:
        if path in KEEP:
            continue
        write_file(path, read_source(path))
        written += 1
    for path in ADD:
        write_file(path, read_source(path))
        written += 1
    print('manga-only: wrote %d files from %s@%s' % (written, FORK_REPO, FORK_COMMIT[:8]))

    # 3. drop the modules that only served video / novels, where the checkout includes them
    patch_text('settings.gradle', [
        ("':reader-core', ':reader-novel',", "':reader-core',"),
        ("':desktop-runtime',\n    ':desktop-player', ':core-ui',", "':desktop-runtime',\n    ':core-ui',"),
    ], required=False)

    # 4. remove the activities and service that no longer exist
    manifest = open('app/src/main/AndroidManifest.xml', encoding='utf-8').read()
    for pattern in MANIFEST_COMPONENTS:
        manifest, n = re.subn(pattern, '', manifest, flags=re.S)
        if n != 1:
            die('manifest component not found: %s' % pattern)
    open('app/src/main/AndroidManifest.xml', 'w', encoding='utf-8').write(manifest)

    # 5. dependencies: video player stack, OCR/translation natives out; media3-common stays
    gradle = open('app/build.gradle', encoding='utf-8').read().split('\n')
    kept, dropped = [], 0
    for line in gradle:
        if any(tok in line for tok in DROP_DEP_TOKENS):
            dropped += 1
            continue
        kept.append(line)
    gradle = '\n'.join(kept)
    if 'media3-common' not in gradle:
        gradle = gradle.replace(
            '\timplementation libs.nanohttpd',
            "\t// Legado script bridge still uses MediaItem from media3-common.\n"
            "\timplementation 'androidx.media3:media3-common:1.9.3'\n"
            '\timplementation libs.nanohttpd',
            1,
        )
    # 6. ship Arabic + English resources only (the other locales are most of resources.arsc)
    gradle = gradle.replace(
        '\t\t\tgenerateLocaleConfig false',
        '\t\t\tgenerateLocaleConfig false\n'
        '\t\t\t// Keep only the locales this build is used in; the rest are stripped from resources.arsc.\n'
        "\t\t\tlocaleFilters += ['en', 'ar']",
        1,
    )
    if "localeFilters += ['en', 'ar']" not in gradle:
        die('localeFilters anchor missing in app/build.gradle')
    open('app/build.gradle', 'w', encoding='utf-8').write(gradle)
    print('manga-only: dropped %d dependency lines, kept media3-common, locales en+ar' % dropped)

    # 7. local library read-status preference (their library code uses it)
    patch_text('app/src/main/kotlin/org/skepsun/kototoro/core/prefs/AppSettings.kt', [
        ('import org.skepsun.kototoro.list.domain.ListSortOrder\n',
         'import org.skepsun.kototoro.list.domain.ListSortOrder\n'
         'import org.skepsun.kototoro.local.domain.model.LocalReadStatusFilter\n'),
        ('    var isDetailsSummaryCardsEnabled: Boolean',
         APP_SETTINGS_PROP + '    var isDetailsSummaryCardsEnabled: Boolean'),
        ('        const val KEY_EXPLORE_PAGE = "explore_page"\n',
         '        const val KEY_EXPLORE_PAGE = "explore_page"\n'
         '        const val KEY_LOCAL_READ_STATUS_FILTER = "local_read_status_filter"\n'),
    ])

    # 8. assets that only the removed OCR/upscaling code used
    for path in DELETE_ASSETS:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)
    print('manga-only: removed OCR model and upscaling shader assets')

    print('manga-only: done')


if __name__ == '__main__':
    main()
