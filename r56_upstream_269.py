#!/usr/bin/env python3
"""KoTo Lite r56: the same app on the upstream Kototoro 2.6.9 base.

manga_build.sh now checks out v2.6.9 (was v2.6.7) before the patch, the
manga-only merge and the r6-r55 chain. This step only records the base move
and bumps versionCode 1341 (r55) -> 1342, asserting the base really is 2.6.9
and the database version is unchanged, so his library carries over.
"""
import os
import sys

GRADLE = 'app/build.gradle'
DB = 'core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/MangaDatabase.kt'


def die(message):
    print('r56: ' + message)
    sys.exit(1)


def read(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


gradle = read(GRADLE)
if not any(f"versionName = '{v}'" in gradle for v in ('2.6.9','2.6.10','2.6.11','2.6.12','2.7.0','2.7.1','2.7.2','2.7.3','2.7.4')):
    die('base is not upstream 2.6.9+')
if not any(f'DATABASE_VERSION = {v}' in read(DB) for v in (93,94)):
    die('database version changed upstream; check migration before shipping')
if gradle.count('\t\tversionCode = 1341') != 1:
    die('expected versionCode 1341 from r55')
gradle = gradle.replace('\t\tversionCode = 1341', '\t\tversionCode = 1342')

# The manga-only merge (-X theirs) takes the fork's older head of
# app/build.gradle, which predates upstream's LAN-sync defs, while the
# upstream body below still references them (sourceSets, buildConfigField).
# Restore the defs, off: KoTo-Lite ships without LAN sync, so the
# noLanCamera source set is used everywhere.
LAN_DEFS = (
    "def lanPairingExperimental = false\n"
    "def lanSyncRelease = false\n"
    "def lanPairingNativeArtifact = null\n"
)
if 'def lanPairingExperimental' not in gradle:
    anchor = "def arm64OnlyBuild = gradle.startParameter.projectProperties.containsKey('mangaOnlyArm64')\n"
    if gradle.count(anchor) != 1:
        die('arm64OnlyBuild anchor not found for LAN defs')
    gradle = gradle.replace(anchor, anchor + LAN_DEFS)
for name in ('lanPairingExperimental', 'lanSyncRelease', 'lanPairingNativeArtifact'):
    if ('def ' + name) not in gradle:
        die('missing gradle def ' + name)

with open(GRADLE, 'w', encoding='utf-8') as handle:
    handle.write(gradle)

# 2.6.8/2.6.9 added LAN-sync files (and one video layout) that reference
# packages KoTo-Lite strips (sync.google, sync.lan, video.ui player helpers).
# The merge kept these upstream-only additions inside fork-deleted areas, so
# they dangle. KoTo-Lite ships without sync/video: remove the whole surface.
# Verified no compiled referrers outside this set (settings entries are not
# wired in; the noLanCamera stub stays harmless).
DANGLING = [
    'core-domain/src/commonMain/kotlin/org/skepsun/kototoro/history/domain/HistorySyncReconciler.kt',
    'core-library/src/commonMain/kotlin/org/skepsun/kototoro/core/library/LanWorkImport.kt',
    'core-library/src/commonMain/kotlin/org/skepsun/kototoro/core/library/LibraryLanProgressSync.kt',
    'core-library/src/androidMain/kotlin/org/skepsun/kototoro/core/library/AndroidLanDeviceIdentity.kt',
    'core-library/src/androidMain/kotlin/org/skepsun/kototoro/core/library/AndroidLanDiscovery.kt',
    'core-library/src/androidMain/kotlin/org/skepsun/kototoro/core/library/AndroidLanForegroundPairing.kt',
    'core-library/src/androidMain/kotlin/org/skepsun/kototoro/core/library/AndroidLanPairedProgress.kt',
    'core-library/src/androidMain/kotlin/org/skepsun/kototoro/core/library/AndroidLanPairingSettingsSession.kt',
    'core-library/src/androidMain/kotlin/org/skepsun/kototoro/core/library/AndroidLanSyncSettingsSession.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/LanPairingLuma.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/LanPairingSettingsEntry.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/LanSyncSettingsEntry.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/video/ui/compose/VideoPlaybackLayout.kt',
    # actual with no expect: the expect lived in the stripped sync.lan surface
    'core-domain/src/jvmSharedMain/kotlin/org/skepsun/kototoro/sync/lan/LanSecureRandom.kt',
    'core-domain/src/iosMain/kotlin/org/skepsun/kototoro/sync/lan/LanSecureRandom.kt',
    # jvmMain IS compiled (core-library jvm target): whole desktop LAN surface dangles
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/DesktopLanLocalLink.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/DesktopLanPeerSession.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/JvmLanForegroundPairing.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/JvmLanPairingConnection.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/JvmLanPakeAuthenticator.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/LanLocalEndpointPolicy.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/LanNearbySync.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/LanPeerTrustStore.kt',
    'core-library/src/jvmMain/kotlin/org/skepsun/kototoro/core/library/LanTlsPeerTransport.kt',
]
for path in DANGLING:
    if os.path.exists(path):
        os.remove(path)
        print('r56: removed dangling ' + path)

# 2.6.9 details screen gained a duplicate-favourite check whose view model
# and sheet live in migration.ui, which KoTo-Lite strips; the merge kept the
# usages but not the declarations (run #27: unresolved duplicateViewModel /
# duplicateResult / skipDuplicateSheet). Remove the check: favouriting goes
# straight to the default category or the category dialog, as before.
DETAILS = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreen.kt'
details = read(DETAILS)
old_flow = """    var pendingDuplicateCheck by remember { mutableStateOf(false) }
    // A plain tap on the heart saves into the default category when one is set; a long press always asks.
    var saveToDefaultCategory by remember { mutableStateOf(false) }
    val favouriteScope = rememberCoroutineScope()
    val startFavouriteFlow: (Boolean) -> Unit = { useDefault ->
        val current = content
        if (current != null && favouriteCategories.isEmpty()) {
            saveToDefaultCategory = useDefault
            pendingDuplicateCheck = true
        } else {
            detailsScreenState.setShowFavoriteDialog(true)
        }
    }
"""
new_flow = """    // A plain tap on the heart saves into the default category when one is set; a long press always asks.
    val favouriteScope = rememberCoroutineScope()
    val startFavouriteFlow: (Boolean) -> Unit = { useDefault ->
        if (useDefault && content != null && favouriteCategories.isEmpty()) {
            favouriteScope.launch {
                if (!viewModel.saveToDefaultFavouriteCategory()) {
                    detailsScreenState.setShowFavoriteDialog(true)
                }
            }
        } else {
            detailsScreenState.setShowFavoriteDialog(true)
        }
    }
"""
if details.count(old_flow) != 1:
    die('startFavouriteFlow anchor not found')
details = details.replace(old_flow, new_flow)

old_preview = """    var savedElsewhere by remember(previewContent?.id, previewContent?.source?.name) {
        mutableStateOf<FavouriteTitle?>(null)
    }
    LaunchedEffect(lifecycleOwner, previewContent?.id, previewContent?.source?.name,
        previewContent?.title, previewContent?.altTitles) {
        val current = previewContent ?: return@LaunchedEffect
        lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            savedElsewhere = duplicateViewModel.preview(current)
        }
    }
"""
if details.count(old_preview) != 1:
    die('savedElsewhere preview anchor not found')
details = details.replace(old_preview, '    val savedElsewhere: FavouriteTitle? = null\n')

start = details.find('            val pendingDuplicateResult =')
end = details.find('            if (showFavoriteDialog', start)
if start < 0 or end < 0:
    die('pending duplicate block anchors not found')
details = details[:start] + details[end:]
for name in ('duplicateViewModel', 'duplicateResult', 'skipDuplicateSheet',
             'DuplicateFavouriteSheet', 'pendingDuplicateCheck', 'saveToDefaultCategory'):
    if name in details:
        die('details still references ' + name)
with open(DETAILS, 'w', encoding='utf-8') as handle:
    handle.write(details)
print('r56: removed duplicate-favourite check from details')

# Same stripped surface in the scrollable: migrationTitle() has no definition.
SCROLLABLE = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreenScrollable.kt'
scrollable = read(SCROLLABLE)
scrollable = scrollable.replace(
    'import org.skepsun.kototoro.migration.ui.migrationTitle\n', '')
start = scrollable.find('        if (savedElsewhere != null) {')
end = scrollable.find('        if (sourceHealthNotice != null) {', start)
if start < 0 or end < 0:
    die('savedElsewhere banner anchors not found')
scrollable = scrollable[:start] + scrollable[end:]
if 'migrationTitle' in scrollable:
    die('scrollable still references migrationTitle')
with open(SCROLLABLE, 'w', encoding='utf-8') as handle:
    handle.write(scrollable)
print('r56: removed saved-elsewhere banner from details scrollable')

# 2.6.9 added a video-download quality preview helper at the end of
# ChaptersPagesViewModel; its types (VideoCandidate, QualityProbeResult,
# VideoSubtitleOption, resolveDownloadVideoCandidate) live in the stripped
# video surface and nothing in the manga app calls it (run #28).
PAGER_VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/pager/ChaptersPagesViewModel.kt'
pager_vm = read(PAGER_VM)
marker = '/** Only the selected sample is resolved here.'
start = pager_vm.find(marker)
if start < 0:
    die('videoDownloadPreview marker not found')
pager_vm = pager_vm[:start].rstrip() + '\n'
for name in ('videoDownloadPreview', 'VideoCandidate', 'QualityProbeResult',
             'VideoSubtitleOption', 'resolveDownloadVideoCandidate'):
    if name in pager_vm:
        die('pager view model still references ' + name)
with open(PAGER_VM, 'w', encoding='utf-8') as handle:
    handle.write(pager_vm)
print('r56: removed orphan video download preview helper')

print('r56: rebuilt on upstream 2.6.9, versionCode 1342')
