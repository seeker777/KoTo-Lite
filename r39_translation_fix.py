#!/usr/bin/env python3
"""KoTo Lite r39: a first load says it is loading.

r38 made a stored chapter list draw the screen, but a title that had never been loaded still showed
a finished-looking placeholder ("Unknown author", "No description", chapters "-") for as long as the
source took, with the dock reading "Read". The first load is a silent load, so the loading counter the
dock reads never moved. Now the details screen carries its own load phase: while it has nothing to
draw it says what it is waiting on and names the source, the dock reads "Loading..." and is disabled,
the wait is capped at fifteen seconds, and past the cap the screen says the source did not answer and
offers Retry.
"""
import re
import sys

UI_STATE = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsUiState.kt'
VM = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
SCREEN = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreen.kt'
SCROLL = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsScreenScrollable.kt'
HEADER = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/compose/DetailsHeader.kt'
GRADLE = 'app/build.gradle'
STRINGS = 'app/src/main/res/values/strings.xml'
STRINGS_AR = 'app/src/main/res/values-ar/strings.xml'

ELLIPSIS = chr(0x2026)


def die(message):
    print('r39: ' + message)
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


def add_import(path, line):
    text = read(path)
    if line in text:
        return
    index = text.index('\nimport ')
    write(path, text[:index] + '\n' + line + text[index:])


# 1. the load phase itself
rep(
    UI_STATE,
    'data class DetailsPrimaryUiState(',
    '''/**
 * How the details screen's own load is going. The screen needs this apart from the loading counter:
 * the first load runs silently (no pull-to-refresh ring on entry), so the counter says nothing while
 * a title that has never been loaded waits on its source.
 */
sealed interface DetailsLoadPhase {

    /** Nothing has been asked for yet. */
    data object Idle : DetailsLoadPhase

    /** The source has been asked and the screen has nothing to draw until it answers. */
    data object Loading : DetailsLoadPhase

    /** The load has put something on the screen. */
    data object Loaded : DetailsLoadPhase

    /** The capped wait ran out or the source refused: the screen has to say so. */
    data object Failed : DetailsLoadPhase
}

data class DetailsPrimaryUiState(''',
)

rep(
    UI_STATE,
    '    val isLoading: Boolean = false,\n    val entityRelationSections: List<EntityRelationSection> = emptyList(),',
    '    val isLoading: Boolean = false,\n    val loadPhase: DetailsLoadPhase = DetailsLoadPhase.Idle,\n'
    '    val entityRelationSections: List<EntityRelationSection> = emptyList(),',
)

# 2. the view model publishes it and caps the wait
add_import(VM, 'import kotlinx.coroutines.delay')

rep(
    VM,
    '    private val detailsHeaderUiState = combine(',
    '''    /** What the screen shows while it has nothing yet; the loading counter stays out of this. */
    private val detailsLoadPhase = MutableStateFlow<DetailsLoadPhase>(DetailsLoadPhase.Idle)

    private val detailsHeaderUiState = combine(''',
)

rep(
    VM,
    '    }.stateIn(viewModelScope + Dispatchers.Default, SharingStarted.Eagerly, DetailsPrimaryUiState())',
    '    }.combine(detailsLoadPhase) { state, phase -> state.copy(loadPhase = phase) }\n'
    '        .stateIn(viewModelScope + Dispatchers.Default, SharingStarted.Eagerly, DetailsPrimaryUiState())',
)

rep(
    VM,
    '''    private suspend fun doLoadBody(force: Boolean) {
        val localVersionAtLoad = localRefreshMutex.withLock { localRefreshVersion }
        val resolvedIntent = currentLoadIntentOverride ?: intent
''',
    '''    private suspend fun doLoadBody(force: Boolean) {
        val localVersionAtLoad = localRefreshMutex.withLock { localRefreshVersion }
        val resolvedIntent = currentLoadIntentOverride ?: intent
        // The screen reports its own load from here on, capped: a source that never answers must not
        // leave a placeholder standing for minutes.
        detailsLoadPhase.value = DetailsLoadPhase.Loading
        val loadCapJob = viewModelScope.launch {
            delay(FIRST_LOAD_CAP_MS)
            detailsLoadPhase.update { phase ->
                if (phase is DetailsLoadPhase.Loading) DetailsLoadPhase.Failed else phase
            }
        }
''',
)

rep(
    VM,
    '''            }.collect { details ->
                if (requestedMangaId != null && activeMangaIdFlow.value != requestedMangaId) {
''',
    '''            }.collect { details ->
                if (details.isLoaded || details.allChapters.isNotEmpty()) {
                    loadCapJob.cancel()
                    detailsLoadPhase.value = DetailsLoadPhase.Loaded
                }
                if (requestedMangaId != null && activeMangaIdFlow.value != requestedMangaId) {
''',
)

rep(
    VM,
    '''        } catch (error: Throwable) {
            if (error !is CancellationException) {
                Log.e(DETAILS_TRACE_TAG, "load.failed force=$force requestedMangaId=$requestedMangaId", error)
            }
            throw error
        }
''',
    '''        } catch (error: Throwable) {
            loadCapJob.cancel()
            detailsLoadPhase.value = if (error is CancellationException) {
                DetailsLoadPhase.Idle
            } else {
                DetailsLoadPhase.Failed
            }
            if (error !is CancellationException) {
                Log.e(DETAILS_TRACE_TAG, "load.failed force=$force requestedMangaId=$requestedMangaId", error)
            }
            throw error
        }
''',
)

rep(
    VM,
    'private const val DETAILS_TRACE_TAG = "DetailsTrace"',
    'private const val DETAILS_TRACE_TAG = "DetailsTrace"\n'
    '\n'
    '/** How long a first load may hold the screen before it has to admit the source did not answer. */\n'
    'private const val FIRST_LOAD_CAP_MS = 15_000L',
)

# 3. the screen: loading for everything except the pull-to-refresh ring
add_import(SCREEN, 'import org.skepsun.kototoro.details.ui.DetailsLoadPhase')

rep(
    SCREEN,
    '    val isLoading = detailsPrimaryUiState.isLoading\n',
    '''    val isRefreshInFlight = detailsPrimaryUiState.isLoading
    // The first load has nothing to draw yet: it has to read as loading everywhere except the
    // pull-to-refresh ring, which stays quiet when a screen is entered.
    val hasChaptersOnScreen = detailsPrimaryUiState.mangaDetails?.allChapters?.isNotEmpty() == true
    val isFirstLoad = detailsPrimaryUiState.loadPhase == DetailsLoadPhase.Loading && !hasChaptersOnScreen
    val detailsLoadFailed = detailsPrimaryUiState.loadPhase == DetailsLoadPhase.Failed && !hasChaptersOnScreen
    val isLoading = isRefreshInFlight || isFirstLoad
''',
)

rep(SCREEN, 'isRefreshing = isLoading,', 'isRefreshing = isRefreshInFlight,', count=2)

text = read(SCREEN)
text, replaced = re.subn(
    r'(?m)^(\s*)onPlayFromFirstClick = playFromFirstEpisode,$',
    lambda match: match.group(0)
    + '\n' + match.group(1) + 'isDetailsLoading = isFirstLoad,'
    + '\n' + match.group(1) + 'detailsLoadFailed = detailsLoadFailed,'
    + '\n' + match.group(1) + 'onRetryLoad = { viewModel.reload() },',
    text,
)
if replaced != 2:
    die('DetailsScrollableContent call sites: expected 2, found %d' % replaced)
write(SCREEN, text)

# 4. the scrollable content passes it down
rep(
    SCROLL,
    '''    onOpenChapter: (Long) -> Unit = {},
    onPlayFromFirstClick: () -> Unit = {},
) {
''',
    '''    onOpenChapter: (Long) -> Unit = {},
    onPlayFromFirstClick: () -> Unit = {},
    /** The first load has nothing to draw yet: the header must not pretend the screen is ready. */
    isDetailsLoading: Boolean = false,
    /** The capped wait is over and the source never answered. */
    detailsLoadFailed: Boolean = false,
    onRetryLoad: () -> Unit = {},
) {
''',
)

rep(
    SCROLL,
    '''        DetailsHeader(
            mangaDetails = mangaDetails,
''',
    '''        DetailsHeader(
            isDetailsLoading = isDetailsLoading,
            detailsLoadFailed = detailsLoadFailed,
            onRetryLoad = onRetryLoad,
            mangaDetails = mangaDetails,
''',
)

# 5. the header says what it is waiting on instead of faking an answer
rep(
    HEADER,
    '''    onManageTrackingSuggestion: (org.skepsun.kototoro.tracking.discovery.domain.TrackingSiteMatchResult) -> Unit,
) {
''',
    '''    onManageTrackingSuggestion: (org.skepsun.kototoro.tracking.discovery.domain.TrackingSiteMatchResult) -> Unit,
    /** The first load has nothing to draw yet: placeholders must not pretend the screen is ready. */
    isDetailsLoading: Boolean = false,
    /** The capped wait is over and the source never answered. */
    detailsLoadFailed: Boolean = false,
    onRetryLoad: () -> Unit = {},
) {
''',
)

rep(
    HEADER,
    '    val author = primaryAuthor ?: stringResource(R.string.unknown_author)\n'
    '    val hasKnownAuthor = primaryAuthor != null\n',
    '    val unknownAuthor = stringResource(R.string.unknown_author)\n'
    '    val author = primaryAuthor ?: if (isDetailsLoading) "' + ELLIPSIS + '" else unknownAuthor\n'
    '    val hasKnownAuthor = primaryAuthor != null || isDetailsLoading\n',
)

rep(
    HEADER,
    '''    val chapterProgressLabel = when {
        readProgress != null -> "${readProgress.finished}/${historyInfo.totalChapters}"
''',
    '''    val chapterProgressLabel = when {
        isDetailsLoading -> "''' + ELLIPSIS + '''"
        readProgress != null -> "${readProgress.finished}/${historyInfo.totalChapters}"
''',
)

rep(
    HEADER,
    '    val stateLabel = state?.let { stringResource(it.titleResId) } ?: stringResource(R.string.unknown)\n',
    '''    val stateLabel = when {
        state != null -> stringResource(state.titleResId)
        isDetailsLoading -> "''' + ELLIPSIS + '''"
        else -> stringResource(R.string.unknown)
    }
''',
)

rep(
    HEADER,
    '''                if (isSupplementalMetadataSelected && hasSupplementalMetadataDescription) {
                    SupplementalMetadataDescription(properties = visibleSupplementalMetadataProperties)
                } else {
''',
    '''                if (isDetailsLoading || detailsLoadFailed) {
                    // Nothing to read yet: say what the screen is waiting on, or that it gave up.
                    DetailsLoadStatusLine(
                        sourceName = content?.source?.name,
                        failed = detailsLoadFailed,
                        onRetry = onRetryLoad,
                    )
                } else if (isSupplementalMetadataSelected && hasSupplementalMetadataDescription) {
                    SupplementalMetadataDescription(properties = visibleSupplementalMetadataProperties)
                } else {
''',
)

add_import(HEADER, 'import androidx.compose.material3.TextButton')
add_import(HEADER, 'import androidx.compose.material3.CircularProgressIndicator')

text = read(HEADER)
write(HEADER, text.rstrip() + '''

/**
 * What a details screen says while it has nothing to show yet: the source it is waiting on, and once
 * the capped wait is over, that the source did not answer and a way to ask again.
 */
@Composable
private fun DetailsLoadStatusLine(
    sourceName: String?,
    failed: Boolean,
    onRetry: () -> Unit,
) {
    val name = sourceName?.takeIf { it.isNotBlank() } ?: stringResource(R.string.source)
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (failed) {
            Text(
                text = stringResource(R.string.details_load_failed_source, name),
                modifier = Modifier.weight(1f, fill = false),
                style = MaterialTheme.typography.bodyMedium,
            )
            TextButton(onClick = onRetry) {
                Text(text = stringResource(R.string.retry))
            }
        } else {
            CircularProgressIndicator(
                modifier = Modifier.size(16.dp),
                strokeWidth = 2.dp,
            )
            Text(
                text = stringResource(R.string.details_loading_from_source, name),
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}
''')

# 6. the two sentences, in both shipped languages
arabic_loading = 'جارٍ تحميل الفصول من %1$s'
arabic_failed = 'تعذّر الوصول إلى %1$s'
for path, loading, failed in (
    (STRINGS, 'Loading chapters from %1$s' + ELLIPSIS, "Couldn\\'t reach %1$s"),
    (STRINGS_AR, arabic_loading + ELLIPSIS, arabic_failed),
):
    text = read(path)
    if 'name="details_loading_from_source"' in text:
        die('%s: string already present' % path)
    index = text.rindex('</resources>')
    block = (
        '    <string name="details_loading_from_source">' + loading + '</string>\n'
        '    <string name="details_load_failed_source">' + failed + '</string>\n'
    )
    write(path, text[:index] + block + text[index:])

need(VM, 'FIRST_LOAD_CAP_MS')
need(SCREEN, 'val isFirstLoad =')
need(SCROLL, 'isDetailsLoading = isDetailsLoading')
need(HEADER, 'DetailsLoadStatusLine(')

# 7. version code
text = read(GRADLE)
match = re.search(r'versionCode = (\d+)', text)
if match is None:
    die('versionCode line not found')
if match.group(1) != '1324':
    die('versionCode is %s, expected 1324 from r38' % match.group(1))
write(GRADLE, text.replace(match.group(0), 'versionCode = 1325', 1))

print('r39: first load says it is loading, capped at 15s, retry offered, versionCode 1325')
