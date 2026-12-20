#!/usr/bin/env python3
"""KoTo Lite r71: the same app on the upstream Kototoro 2.7.4 base.

manga_build.sh now checks out v2.7.4 (was v2.6.12) before the patch, the
manga-only merge and the r6-r70 chain. This step records the base move and
bumps versionCode 1357 (r70) -> 1358, asserting the base really is 2.7.4 and
that the database version is still 94, so his library carries over with no
migration.

What 2.7.x actually brings a manga-only build (the rest of the 38-commit
range is iOS, desktop, video and novel, which KoTo Lite does not ship):
- TachiyomiX extensions report their reading mode and content rating
  (upstream #1161, #1159), so titles from them open in the right reader mode
  and are no longer filtered out by rating.
- Favourites keep the cover the user picked (#1169).
- androidx.navigationevent pinned to 1.2.0, fixing the predictive-back crash
  (#1152).
- iOS Glass selection chrome and navigation polish (#1163, #1138, #1129).
The reader files stay KoTo Lite's own, because the manga-only merge keeps the
fork side: upstream's reader changes in this range (#1137 scrubber seeking,
#1164 hide menu blur) are therefore NOT in this build.
"""
import sys

GRADLE = 'app/build.gradle'
DB = 'core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/MangaDatabase.kt'
MIGRATION = 'core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/migrations/Migration93To94.kt'


def die(message):
    print('r71: ' + message)
    sys.exit(1)


with open(GRADLE, encoding='utf-8') as handle:
    gradle = handle.read()
with open(DB, encoding='utf-8') as handle:
    db = handle.read()

if "versionName = '2.7.4'" not in gradle:
    die('base is not upstream 2.7.4')
if 'DATABASE_VERSION = 94' not in db:
    die('database version changed upstream; check migration before shipping')
import os
if not os.path.exists(MIGRATION):
    die('migration 93->94 missing')
if gradle.count('\t\tversionCode = 1357') != 1:
    die('expected versionCode 1357 from r70')
gradle = gradle.replace('\t\tversionCode = 1357', '\t\tversionCode = 1358')

# The manga-only merge keeps the fork's older heads for the files it touched,
# so upstream's non-reader Android fixes have to be present in the merged tree
# or the port would be a no-op with a new version number. Check the three that
# matter for a manga reader and fail loudly if one was shadowed by the merge.
CHECKS = {
    'app/src/main/kotlin/eu/kanade/tachiyomi/source/model/SManga.kt': 'contentRating',
    'app/src/main/kotlin/org/skepsun/kototoro/favourites/domain/library/FavouritesCardMapper.kt': 'detailsCoverChoicesSnapshot',
    'gradle/libs.versions.toml': 'navigationevent = "1.2.0"',
}
for path, token in CHECKS.items():
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    if token not in text:
        die('%s missing upstream 2.7 fix token %s' % (path, token))

with open(GRADLE, 'w', encoding='utf-8') as handle:
    handle.write(gradle)
print('r71: base is upstream 2.7.4, DB 94, versionCode 1358')

# --- Fallout from the base move: upstream 2.7.x code that references surfaces
# KoTo Lite does not compile (migration UI, and reader APIs the fork replaced).
# Same shape as r56's dangling list: remove the reference, keep the behaviour.
import os as _os

# 1. New upstream reader file for the slider preview. Nothing else calls it once
#    the fork's reader files are in place, and it uses pipeline APIs that the
#    fork's ComposeReaderImagePipeline does not have (cachedDisplayUri,
#    cachedPageFile).
_ORPHAN = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderSliderPagePreview.kt'
if _os.path.exists(_ORPHAN):
    _os.remove(_ORPHAN)
    print('r71: removed orphan reader preview file')

# 2. History header gained onStatsClick upstream; the fork's HistoryHeader has no
#    such parameter, so the call site must not pass it.
_HISTORY = 'app/src/main/kotlin/org/skepsun/kototoro/history/ui/compose/HistoryScreen.kt'
text = open(_HISTORY, encoding='utf-8').read()
_LINE = '                    onStatsClick = if (inactive) ({}) else onStatsClick,\n'
if _LINE in text:
    text = text.replace(_LINE, '')
    open(_HISTORY, 'w', encoding='utf-8').write(text)
    print('r71: history header stats click dropped')
if 'onStatsClick =' in text:
    die('history header still passes onStatsClick')

# 3. Migration UI is not compiled in KoTo Lite, so appRouter.openMigration does
#    not exist. The selection action stays in the menu and only clears/closes.
_AC = 'app/src/main/kotlin/org/skepsun/kototoro/list/ui/compose/AppContentListRoute.kt'
text = open(_AC, encoding='utf-8').read()
_OLD_C = '                                SelectionAction.MIGRATE -> {\n                                    // Favourites selects work and folder keys. Migration looks up stored manga.\n                                    val ids = selectionWorkIds\n                                    coroutineScope.launch {\n                                        val targets = resolveContents(ids).mapTo(linkedSetOf()) { it.id }\n                                        if (targets.isNotEmpty()) appRouter.openMigration(targets.toLongArray())\n                                    }\n                                    if (!glass) updateSelection(emptySet())\n                                }'
_NEW_C = '                                SelectionAction.MIGRATE -> {\n                                    // KoTo Lite compiles no migration screen: the action only clears the selection.\n                                    if (!glass) updateSelection(emptySet())\n                                }'
if _OLD_C not in text:
    die('AppContentListRoute MIGRATE anchor missing')
text = text.replace(_OLD_C, _NEW_C)
if 'openMigration' in text:
    die('AppContentListRoute still calls openMigration')
open(_AC, 'w', encoding='utf-8').write(text)
print('r71: list migrate action no longer calls the stripped migration screen')

_MS = 'app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/MainShellScene.kt'
text = open(_MS, encoding='utf-8').read()
_OLD_D = '                                    SelectionAction.MIGRATE -> {\n                                        val targets = selectedModels.storedContentIds()\n                                        if (targets.isNotEmpty()) appRouter.openMigration(targets)\n                                        if (!glassHistory) closeHistorySelection()\n                                    }'
_NEW_D = '                                    SelectionAction.MIGRATE -> {\n                                        // KoTo Lite compiles no migration screen: the action only closes the selection.\n                                        if (!glassHistory) closeHistorySelection()\n                                    }'
if _OLD_D not in text:
    die('MainShellScene MIGRATE anchor missing')
text = text.replace(_OLD_D, _NEW_D)
if 'openMigration' in text:
    die('MainShellScene still calls openMigration')
open(_MS, 'w', encoding='utf-8').write(text)
print('r71: history migrate action no longer calls the stripped migration screen')

# 4. AppRouter's duplicate-aware favourite dialog lives in migration.ui, which
#    KoTo Lite strips; fall back to the category dialog that is compiled in.
_ROUTER = 'app/src/main/kotlin/org/skepsun/kototoro/core/nav/AppRouter.kt'
text = open(_ROUTER, encoding='utf-8').read()
_OLD_R = """                } else {
                    DuplicateAwareFavoriteDialog(single, dismiss, report)
                }"""
_NEW_R = """                } else {
                    FavoriteCategoryDialogRoute(
                        manga = mangaList,
                        feedback = report,
                        onManageCategories = ::openFavoriteCategories,
                        onDismiss = dismiss,
                    )
                }"""
if _OLD_R not in text:
    die('AppRouter duplicate dialog anchor missing')
text = text.replace(_OLD_R, _NEW_R)
if 'DuplicateAwareFavoriteDialog' in text:
    die('AppRouter still references DuplicateAwareFavoriteDialog')
open(_ROUTER, 'w', encoding='utf-8').write(text)
print('r71: favourite dialog uses the compiled-in category route')

