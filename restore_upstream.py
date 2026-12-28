#!/usr/bin/env python3
"""Restore upstream files that the manga-only merge left as a stale hybrid.

The merge in manga_build.sh takes the manga-only fork's side on conflicting hunks.
For files upstream refactored between the fork's base and this upstream version, that
leaves a file that is neither version: new code calling helpers the old hunks dropped.
Every path below is a file whose merged content matched neither side, whose upstream
version references none of the classes this build removes, and that the KoTo Lite
patches do not touch. Taking upstream's version of those is what compiles.
"""
import os
import subprocess
import sys

PATHS = [
    'app/src/main/kotlin/org/skepsun/kototoro/backups/domain/BackupPayloadGuard.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/core/prefs/ReaderControl.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/details/domain/DetailsLoadUseCase.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsDock.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/explore/data/ContentSourcesRepository.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/home/ui/HomeRoute.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/home/ui/compose/HomeScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/list/ui/compose/AppContentListRoute.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/domain/model/LocalManga.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/ui/LocalListViewModel.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/ui/compose/ImportDialog.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/main/ui/MainActivity.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/main/ui/MainChromeController.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/KototoroTopBar.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/main/ui/welcome/WelcomeViewModel.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/domain/ChaptersLoader.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/image/KototoroImagePipelineAdapter.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderActivityScaffold.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderController.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderOptionsSheet.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderPageComponents.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderScreenRoot.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeSceneHorizontalReader.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeScenePagedReader.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeSceneWebtoonReader.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/remotelist/ui/RemoteListViewModel.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/local/ui/compose/LocalDownloadsCard.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/StorageAndNetworkSettingsRoute.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/DownloadsSettingsScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/ReaderSettingsSearchNavigation.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/SpacesSettingsScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/sources/catalog/SourcesCatalogScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/sources/unified/UnifiedSourcesScreenBody.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/storage/directories/ContentDirectoriesScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceCatalogRepository.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/space/data/DefaultSpaceRepository.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/space/domain/SpaceModels.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/space/ui/SpaceBrowseScope.kt',
    'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderTapGrid.kt',
    'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/reader/ui/compose/design/ReaderChrome.kt',
]

# Files upstream has and the merge dropped, which upstream code kept in this build still
# needs (upstream's shell links to the local-downloads card route).
CREATE = [
    'app/src/main/kotlin/org/skepsun/kototoro/local/ui/compose/LocalDownloadsCard.kt',
]

def main():
    sha_file = '/tmp/upstream_sha'
    if not os.path.exists(sha_file):
        print('no upstream sha recorded, skipping restore')
        return 1
    sha = open(sha_file).read().strip()
    restored = 0
    for p in PATHS:
        if not os.path.exists(p):
            continue
        r = subprocess.run(['git', 'checkout', sha, '--', p], capture_output=True, text=True)
        if r.returncode != 0:
            print('could not restore', p, r.stderr.strip()[:200])
        else:
            restored += 1
    created = 0
    for p in CREATE:
        r = subprocess.run(['git', 'checkout', sha, '--', p], capture_output=True, text=True)
        if r.returncode != 0:
            print('could not create', p, r.stderr.strip()[:200])
        else:
            created += 1
    print('restored upstream versions of', restored, 'files;', created, 'upstream-only files created')
    return 0

if __name__ == '__main__':
    sys.exit(main())
