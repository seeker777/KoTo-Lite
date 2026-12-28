#!/usr/bin/env python3
"""kotolite r5: drop the discovery feed from Explore and the Spaces settings."""
import os, re, shutil, sys

R = sys.argv[1] if len(sys.argv) > 1 else '.'
APP = R + '/app/src/main/kotlin/org/skepsun/kototoro'
SECTIONS = os.environ.get('R5_SECTIONS', 'discover,spaces').split(',')


def rd(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def wr(p, s):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def rep(p, old, new='', count=1):
    s = rd(p)
    if old not in s:
        print('  !! missing in %s: %r' % (os.path.basename(p), old[:90]))
        return False
    wr(p, s.replace(old, new, count))
    return True


def cut(p, start, end, new='', after=None, keep_end=False):
    """Delete from the line containing `start` through `end`, writing `new` in its place."""
    s = rd(p)
    base = s.find(after) if after else 0
    assert base >= 0, '%s: anchor not found %r' % (os.path.basename(p), after[:60])
    i = s.find(start, base)
    assert i >= 0, '%s: start not found %r' % (os.path.basename(p), start[:90])
    j = s.find(end, i)
    assert j >= 0, '%s: end not found %r' % (os.path.basename(p), end[:90])
    if keep_end:
        wr(p, s[:i] + new + s[j:])
    else:
        j += len(end)
        nl = s.find('\n', j)
        if nl != -1:
            j = nl + 1
        wr(p, s[:i] + new + s[j:])


def drop_function(p, start_marker):
    """Delete a whole function, from its declaration through its closing brace at column 0."""
    s = rd(p)
    i = s.find(start_marker)
    assert i >= 0, '%s: function not found %r' % (os.path.basename(p), start_marker[:80])
    j = s.find('\n}\n', i)
    assert j >= 0, '%s: function end not found for %r' % (os.path.basename(p), start_marker[:80])
    j += len('\n}\n')
    while s[j:j + 1] == '\n':
        j += 1
    wr(p, s[:i] + s[j:])


def drop(p):
    if os.path.isdir(p):
        shutil.rmtree(p)
        print('  removed dir %s' % os.path.relpath(p, R))
    elif os.path.exists(p):
        os.remove(p)
        print('  removed %s' % os.path.relpath(p, R))
    else:
        print('  !! no such path %s' % os.path.relpath(p, R))


SHELL = APP + '/main/ui/compose/MainShellScene.kt'
ANCHOR = 'internal fun BrowseTopLevelRouteContent('

NEW_ACTIONS = '''        val actions = listOf(
            KototoroTopBarMenuAction(
                org.skepsun.kototoro.R.string.reorder,
                org.skepsun.kototoro.R.drawable.ic_reorder_handle,
            ) {
                if (!loadingOrder) {
                    loadingOrder = true
                    coroutineScope.launch {
                        try {
                            sourceOrder = exploreViewModel.loadSourceOrder()
                        } catch (e: kotlinx.coroutines.CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            // ignore
                        } finally {
                            loadingOrder = false
                        }
                    }
                }
            },
            // No "manage sources" action here: the menu's own "Extension management" entry
            // already opens that page, and a second row with another name for it only made
            // the menu longer.
            KototoroTopBarMenuAction(
                if (isEmptySourcesHidden) {
                    org.skepsun.kototoro.R.string.show_empty_sources
                } else {
                    org.skepsun.kototoro.R.string.hide_empty_sources
                },
                if (isEmptySourcesHidden) {
                    org.skepsun.kototoro.R.drawable.ic_eye
                } else {
                    org.skepsun.kototoro.R.drawable.ic_eye_off
                },
            ) {
                exploreViewModel.setEmptySourcesHidden(!isEmptySourcesHidden)
            },
        )
'''

NEW_PAGER = '''    CompositionLocalProvider(LocalNavAnimatedVisibilityScope provides animatedVisibilityScope) {
        KototoroExploreHostRoute(
            appRouter = appRouter,
            contentPadding = contentPadding,
            exploreViewModel = exploreViewModel,
            discoverViewModel = discoverViewModel,
            onSourceSelectionTopBarChanged = { selectionState ->
                sourceSelectionTopBarState = selectionState
            },
            onNavigateToDetails = navigateToDetailsWithOrigin,
            onOpenSourceList = { source ->
                mainNavigator.openContentList(source, null, null)
            },
        )
    }
}

'''

if 'discover' in SECTIONS:
    print('== discovery feed')
    for p in (
        'explore/data/DiscoveryFeedConfigRepository.kt',
        'explore/data/DiscoveryFeedRow.kt',
        'explore/domain/DiscoveryFeedLibraryMembership.kt',
        'explore/domain/DiscoveryFeedRowFetcher.kt',
        'explore/domain/DiscoveryFeedRowLoader.kt',
        'explore/ui/DiscoveryFeedUiState.kt',
        'explore/ui/DiscoveryFeedViewModel.kt',
        'explore/ui/compose/DiscoveryFeedManageDialogs.kt',
        'explore/ui/compose/DiscoveryFeedPreviews.kt',
        'explore/ui/compose/DiscoveryFeedScreen.kt',
        'explore/ui/compose/DiscoveryFeedSelection.kt',
        'core/prefs/ExplorePage.kt',
        'main/ui/compose/ExplorePageSwitcher.kt',
    ):
        drop(APP + '/' + p)
    for p in (
        'explore/data/DiscoveryFeedConfigRepositoryTest.kt',
        'main/ui/compose/ExplorePageSwitcherTest.kt',
    ):
        drop(R + '/app/src/test/kotlin/org/skepsun/kototoro/' + p)

    # the view model, its state and the pager that held the feed page
    cut(SHELL, '    val discoveryFeedViewModel = hiltViewModel<', '>()')
    cut(SHELL, '    val discoveryFeedUiState by discoveryFeedViewModel.uiState',
        '        discoveryFeedSources.associateBy { it.name }\n    }')
    cut(SHELL, '    val savedExplorePage by settings.observeAsState(',
        '    val settledExplorePage = explorePageAt(explorePagerState.settledPage)')
    cut(SHELL, '    val browseGridScale by settings.observeAsState(',
        '    val discoveryCardUiPrefs = org.skepsun.kototoro.list.ui.compose.rememberContentCardUiPrefs(settings)')
    cut(SHELL, '    var showManageFeedRowsSheet by rememberSaveable',
        '        editingFeedRowId?.let { id -> discoveryFeedUiState.allRows.firstOrNull { it.id == id } }\n    }')
    cut(SHELL, '    // Cancel in-flight Discovery Feed requests when switching away from Discovery',
        '            discoveryFeedViewModel.cancelInFlightLoads()\n        }\n    }')
    cut(SHELL, '    if (showManageFeedRowsSheet) {',
        '            onDeleteRow = discoveryFeedViewModel::deleteRow,\n        )\n    }')
    cut(SHELL, '    if (showFeedRowEditorSheet) {',
        '                showFeedRowEditorSheet = false\n                editingFeedRowId = null\n            },\n        )\n    }')
    cut(SHELL, '    val feedSelectionTopBarState = org.skepsun.kototoro.explore.ui.compose.discoveryFeedSelectionTopBarState(',
        '                else -> Unit\n            }\n        },\n    )')
    cut(SHELL, '    val sourcesPageLabel = stringResource(org.skepsun.kototoro.R.string.explore_page_sources)',
        '            } else {\n                emptyList()\n            },\n        )\n    }')
    rep(SHELL, '                    segmentedSwitcherState = segmentedSwitcherState,',
        '                    segmentedSwitcherState = null,')
    rep(SHELL, '''                    contextualOverrideState = if (selectedExplorePage == org.skepsun.kototoro.core.prefs.ExplorePage.SOURCES) {
                        currentSourceSelectionTopBarState
                    } else {
                        feedSelectionTopBarState
                    },''', '                    contextualOverrideState = currentSourceSelectionTopBarState,')
    rep(SHELL, '''        ownerRoute,
        exploreViewModel,
        isEmptySourcesHidden,
        selectedExplorePage,
        discoveryFeedUiState.hideInLibrary,
    ) {''', '''        ownerRoute,
        exploreViewModel,
        isEmptySourcesHidden,
    ) {''')
    cut(SHELL, '        val actions = if (selectedExplorePage ==', '        onContextualMenuActionsChanged(',
        new=NEW_ACTIONS, after=ANCHOR, keep_end=True)
    cut(SHELL, '    CompositionLocalProvider(LocalNavAnimatedVisibilityScope provides animatedVisibilityScope) {',
        '@Composable\ninternal fun FeedTopLevelRouteContent(', new=NEW_PAGER, after=ANCHOR, keep_end=True)

    rep(SHELL, 'import org.skepsun.kototoro.core.prefs.ExplorePage\n')
    p = APP + '/main/ui/compose/KototoroTopBarPreviews.kt'
    rep(p, '            // it below the bar (see DiscoveryFeedPreviews).\n', '            // it below the bar.\n')

    # the persisted page choice goes with the pager
    p = APP + '/core/prefs/AppSettings.kt'
    rep(p, '''    var explorePage: ExplorePage
        get() = prefs.getEnumValue(KEY_EXPLORE_PAGE, ExplorePage.SOURCES)
        set(value) = prefs.edit { putEnumValue(KEY_EXPLORE_PAGE, value) }

''')
    rep(p, '        const val KEY_EXPLORE_PAGE = "explore_page"\n')

if 'spaces' in SECTIONS:
    print('== spaces')
    p = APP + '/settings/compose/SettingsRootSections.kt'
    rep(p, '''            settingsRootItem(
                key = "spaces",
                iconRes = R.drawable.ic_list_group,
                iosIconColor = SettingsRootIconColor.ORANGE,
                title = context.getString(R.string.spaces),
                summary = context.getString(R.string.spaces_settings_summary),
                onClick = { onOpenDestination(SettingsDestination.SpacesSettings) },
            ),
''')
    p = APP + '/settings/SettingsDestination.kt'
    rep(p, '    data object SpacesSettings : SettingsDestination\n')

    p = APP + '/settings/SettingsActivity.kt'
    rep(p, 'import org.skepsun.kototoro.settings.compose.SpacesSettingsRoute\n')
    rep(p, '''                SettingsDestination.SpacesSettings -> {
                    outState.putString(STATE_COMPOSE_DESTINATION, COMPOSE_DESTINATION_SPACES_SETTINGS)
                }
''')
    rep(p, '            SettingsDestination.SpacesSettings,\n')
    rep(p, '            SettingsDestination.SpacesSettings -> COMPOSE_DESTINATION_SPACES_SETTINGS\n')
    rep(p, '            SettingsDestination.SpacesSettings -> getString(R.string.spaces)\n')
    rep(p, '''            SettingsDestination.SpacesSettings -> RenderComposeSection(title = getString(R.string.spaces)) {
                SpacesSettingsRoute(settings = kototoroAppSettings)
            }
''')
    rep(p, '            COMPOSE_DESTINATION_SPACES_SETTINGS -> SettingsDestination.SpacesSettings\n')
    rep(p, '        private const val COMPOSE_DESTINATION_SPACES_SETTINGS = "spaces_settings"\n')

    p = APP + '/settings/search/SettingsSearchHelper.kt'
    cut(p, '''        result.add(
            SettingsItem(
                key = "spaces",''', '''                    destination = SettingsDestination.SpacesSettings,
                ),
            )
        }
''')

    for f in (
        'settings/compose/SpacesSettingsScreen.kt',
        'settings/compose/SpacesSettingsViewModel.kt',
        'space/ui/MediaUniverseSheet.kt',
        'space/ui/MediaUniverseViewModel.kt',
    ):
        drop(APP + '/' + f)

    # onboarding: the spaces step only configures what no longer has a screen
    p = APP + '/main/ui/welcome/WelcomeSheet.kt'
    rep(p, '''                        WelcomeSpacesStep(
                            spacesEnabled = spacesEnabled,
                            onSpacesEnabledChange = viewModel::setSpacesEnabled,
                            spaceSwitcherPosition = spaceSwitcherPosition,
                            onSpaceSwitcherPositionChange = viewModel::setSpaceSwitcherPosition,
                        )
''')
    drop_function(p, '@Composable\nprivate fun WelcomeSpacesStep(')

    # manga stays the only built-in space
    p = APP + '/space/domain/SpaceModels.kt'
    cut(p, '        SpaceContext(\n            id = Novel,', '            sortKey = 2,\n        ),', after='object BuiltInSpaces {')

    # tests that pointed at the removed screen
    p = R + '/app/src/test/kotlin/org/skepsun/kototoro/settings/search/SettingsSearchHelperTest.kt'
    s = rd(p)
    i = s.find('@Test\n\tfun `space settings are included in search index`() {')
    assert i >= 0, 'spaces search test not found'
    j = s.find('\n\t}\n', i)
    assert j >= 0, 'spaces search test end not found'
    wr(p, s[:i] + s[j + len('\n\t}\n'):])
    for f in ('space/ui/SpaceSwitcherPanelWidthTest.kt', 'space/ui/SpaceSwitcherPresentationTest.kt'):
        drop(R + '/app/src/test/kotlin/org/skepsun/kototoro/' + f)

# versionCode 1290 (r4) -> 1291
p = R + '/app/build.gradle'
rep(p, '\t\tversionCode = 1290', '\t\tversionCode = 1291')

# leftovers are a bug, not a warning
leftovers = []
for pat in ('discoveryFeed', 'DiscoveryFeed', 'ExplorePage', 'SpacesSettings', 'BuiltInSpaces.Novel', 'BuiltInSpaces.Anime'):
    for base in (APP, R + '/app/src/test/kotlin', R + '/app/src/androidTest/kotlin'):
        for root, _, files in os.walk(base):
            for fn in files:
                if not fn.endswith('.kt'):
                    continue
                fp = os.path.join(root, fn)
                if pat in rd(fp):
                    leftovers.append('%s: %s' % (os.path.relpath(fp, R), pat))
if leftovers:
    print('  leftover references:')
    for l in sorted(set(leftovers)):
        print('    ' + l)

print('r5 strip done')
