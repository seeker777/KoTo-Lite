import glob, os, re, subprocess

def rd(p): return open(p, encoding='utf-8').read()
def wr(p, s): open(p, 'w', encoding='utf-8').write(s)

K = 'app/src/main/kotlin/org/skepsun/kototoro/'

# 1. drop the whole leftover translation package
for d in (K + 'reader/translate',):
    if os.path.isdir(d):
        for dp, dn, fn in os.walk(d, topdown=False):
            for f in fn: os.remove(os.path.join(dp, f))
            for x in dn: os.rmdir(os.path.join(dp, x))
        os.rmdir(d)
        print('removed', d)

def drop_lines_with(path, needle, must=True):
    if not os.path.exists(path): return
    s = rd(path)
    lines = s.split('\n')
    kept = [l for l in lines if needle not in l]
    if len(kept) != len(lines):
        wr(path, '\n'.join(kept))
        print(f'dropped {len(lines)-len(kept)} line(s) with {needle!r} in {path}')
    elif must:
        print(f'note: no line with {needle!r} in {path}')

def drop_let_block(path, marker):
    """Remove a `xxx?.let { ... }` block, brace matched."""
    if not os.path.exists(path): return
    s = rd(path)
    i = s.find(marker)
    if i < 0:
        print('note: marker not found in', path); return
    ls = s.rfind('\n', 0, i) + 1
    j = s.find('{', i)
    depth = 0
    k = j
    while k < len(s):
        c = s[k]
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                break
        k += 1
    end = s.find('\n', k) + 1
    s = s[:ls] + s[end:]
    wr(path, s)
    print('removed let-block from', path)

# ChaptersScreenRoot: imports only
drop_lines_with(K + 'details/ui/pager/chapters/compose/ChaptersScreenRoot.kt', 'reader.translate')
# DownloadWorker: import + consent guard
drop_lines_with(K + 'download/ui/worker/DownloadWorker.kt', 'reader.translate')
p = K + 'download/ui/worker/DownloadWorker.kt'
s = rd(p)
m = re.search(r"\n[ \t]*if \(task\.kind == DownloadTaskKind\.PREPARE_TRANSLATION &&\n[^\n]*isRemoteTranslationAllowed[^\n]*\n[ \t]*\) \{\n(?:.*\n)*?[ \t]*return\n[ \t]*\}\n", s)
if m:
    s = s[:m.start()] + '\n' + s[m.end():]
    wr(p, s); print('removed consent guard from DownloadWorker')
else:
    print('note: consent guard pattern not found')
# ReaderActivity: property + dialog
p = K + 'reader/ui/ReaderActivity.kt'
drop_lines_with(p, 'pendingRemoteTranslationConsent by mutableStateOf')
drop_let_block(p, 'pendingRemoteTranslationConsent?.let')

# 2. put the app identity back: the fork renames the app so it can sit next to the
#    official build, which would make this APK a second app instead of an update
def sub(path, pairs, must=True):
    if not os.path.exists(path):
        print('note: missing', path); return
    s = rd(path)
    o = s
    for a, b in pairs:
        if a in s:
            s = s.replace(a, b)
    if s != o:
        wr(path, s); print('identity restored in', path)
    elif must:
        print('note: nothing to restore in', path)

sub('app/build.gradle', [
    ("applicationId 'org.skepsun.kotoro'", "applicationId 'org.skepsun.kototoro'"),
])
sub('app/src/main/res/values/constants.xml', [
    ('org.skepsun.kotoro.history', 'org.skepsun.kototoro.lite.history'),
    ('org.skepsun.kotoro.favourites', 'org.skepsun.kototoro.lite.favourites'),
    ('org.kotoro.sync', 'org.kototoro.sync'),
])
for f in sorted(glob.glob('app/src/main/res/values*/strings.xml')):
    s = rd(f)
    t = re.sub(r'(<string name="app_name"[^>]*>)[^<]*(</string>)', r'\1KoTo Lite\2', s)
    if t != s:
        wr(f, t); print('app_name set in', f)

# 3. bring back the Notes screen: the fork dropped it with the novel subsystem, but it is
#    part of the manga library (book notes over manga bookmarks and cropped pages)
NOTES_UI = K + 'notes/ui'
if not os.path.isdir(NOTES_UI):
    base_rev = subprocess.run(['git', 'rev-parse', 'HEAD^1'], capture_output=True, text=True).stdout.strip()
    r = subprocess.run(['git', 'checkout', base_rev, '--', NOTES_UI], capture_output=True, text=True)
    print('restored notes/ui from', base_rev[:8], 'rc=', r.returncode, r.stderr.strip()[:200])

# 3a. cut the novel and video rendering the restored notes UI still referenced
p = NOTES_UI + '/BookNotesDetailScreen.kt'
if os.path.exists(p):
    s = rd(p)
    for imp in (
        'import org.skepsun.kototoro.bookmarks.domain.extractNovelBookmarkPreview\n',
        'import org.skepsun.kototoro.reader.novel.annotation.NovelMarkingColor\n',
        'import org.skepsun.kototoro.reader.novel.compose.NovelExcerptData\n',
        'import org.skepsun.kototoro.reader.novel.compose.NovelExcerptSheet\n',
    ):
        s = s.replace(imp, '')
    s = s.replace('NovelExcerptData', 'NoteExcerptData').replace('NovelExcerptSheet', 'NoteExcerptSheet')
    s = s.replace('NovelMarkingColor.fromId(', 'noteMarkingColor(')
    s = s.replace('extractNovelBookmarkPreview(item.imageUrl)', '""')
    s = s.replace('org.skepsun.kototoro.video.ui.compose.formatPlaybackTime(', 'formatNoteTimestamp(')
    wr(p, s)
    print('notes detail screen: novel/video rendering cut')

p = NOTES_UI + '/BookNotesExportHelper.kt'
if os.path.exists(p):
    s = rd(p)
    s = s.replace('import org.skepsun.kototoro.bookmarks.domain.extractNovelBookmarkPreview\n', '')
    s = s.replace('extractNovelBookmarkPreview(note.imageUrl)', '""')
    s = s.replace('org.skepsun.kototoro.video.ui.compose.formatPlaybackTime(', 'formatNoteTimestamp(')
    wr(p, s)
    print('notes export helper: novel/video rendering cut')

p = NOTES_UI + '/AppNotesRoute.kt'
if os.path.exists(p):
    s = rd(p)
    old_video = '''                        is BookNoteItem.VideoNote -> {
                            appRouter.openVideo(manga = content, chapterId = item.chapterId, positionMs = item.positionMs)
                        }'''
    new_video = '''                        is BookNoteItem.VideoNote -> {
                            Toast.makeText(context, R.string.operation_not_supported, Toast.LENGTH_SHORT).show()
                        }'''
    old_novel = '''                        is BookNoteItem.NovelHighlight -> {
                            val state = ReaderState(chapterId = item.chapterId, page = 0, scroll = 0)
                            appRouter.openReader(
                                manga = content,
                                state = state,
                                markingId = item.id,
                                startOffset = item.startOffset,
                                endOffset = item.endOffset,
                                selectedText = item.text,
                            )
                        }'''
    new_novel = '''                        is BookNoteItem.NovelHighlight -> {
                            Toast.makeText(context, R.string.operation_not_supported, Toast.LENGTH_SHORT).show()
                        }'''
    for old, new, label in ((old_video, new_video, 'video'), (old_novel, new_novel, 'novel')):
        if old in s:
            s = s.replace(old, new, 1)
            print('notes route: %s note jump now says the content is not supported' % label)
        else:
            print('WARN: %s note branch not matched in AppNotesRoute' % label)
    s = s.replace(
        'import androidx.compose.ui.Modifier\n',
        'import android.widget.Toast\nimport androidx.compose.ui.Modifier\nimport androidx.compose.ui.platform.LocalContext\n',
        1,
    )
    s = s.replace(
        'import org.skepsun.kototoro.core.nav.AppRouter\n',
        'import org.skepsun.kototoro.R\nimport org.skepsun.kototoro.core.nav.AppRouter\n',
        1,
    )
    s = s.replace(
        '    val uiState by viewModel.uiState.collectAsStateWithLifecycle()\n',
        '    val uiState by viewModel.uiState.collectAsStateWithLifecycle()\n    val context = LocalContext.current\n',
        1,
    )
    wr(p, s)

# 3b. the two small pieces the notes UI used to borrow from the novel and video readers
wr(NOTES_UI + '/NoteExcerptCompat.kt', '''package org.skepsun.kototoro.notes.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

/** What the note excerpt sheet shows: the quoted text or the cropped page, plus the note. */
internal data class NoteExcerptData(
    val selectedText: String,
    val bookTitle: String,
    val chapterTitle: String,
    val author: String,
    val note: String?,
    val imageUri: String? = null,
)

internal class NoteMarkingPalette(val lineColor: Color)

private val NOTE_MARKING_COLORS = listOf(
    Color(0xFFF9A825),
    Color(0xFF7CB342),
    Color(0xFF039BE5),
    Color(0xFFD81B60),
    Color(0xFF8E24AA),
    Color(0xFF6D4C41),
)

internal fun noteMarkingColor(id: Int?): NoteMarkingPalette {
    val size = NOTE_MARKING_COLORS.size
    return NoteMarkingPalette(NOTE_MARKING_COLORS[Math.floorMod(id ?: 0, size)])
}

internal fun formatNoteTimestamp(positionMs: Long): String {
    val totalSeconds = positionMs / 1000L
    return "%d:%02d".format(totalSeconds / 60L, totalSeconds % 60L)
}

@Composable
internal fun NoteExcerptSheet(data: NoteExcerptData, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text(androidx.compose.ui.res.stringResource(android.R.string.ok))
            }
        },
        title = {
            Text(
                text = data.bookTitle.ifBlank { data.chapterTitle },
                style = MaterialTheme.typography.titleMedium,
            )
        },
        text = {
            Column {
                if (data.chapterTitle.isNotBlank()) {
                    Text(text = data.chapterTitle, style = MaterialTheme.typography.labelMedium)
                    Spacer(modifier = Modifier.height(8.dp))
                }
                if (data.selectedText.isNotBlank()) {
                    Text(text = data.selectedText, style = MaterialTheme.typography.bodyMedium)
                }
                val note = data.note
                if (!note.isNullOrBlank()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(text = note, style = MaterialTheme.typography.bodySmall)
                }
            }
        },
    )
}
''')
print('notes excerpt compat written')

# 3c. mount the notes screen back into the bookmarks tab, where 2.5.5 has it
p = K + 'main/ui/compose/MainShellScene.kt'
s = rd(p)
anchor = """    }
}

@Composable
internal fun UpdatedTopLevelRouteContent("""
insert = """    }

    val notesViewModel = spaceBoundHiltViewModel<org.skepsun.kototoro.notes.ui.NotesViewModel>("notes")
    org.skepsun.kototoro.notes.ui.AppNotesRoute(
        contentPadding = contentPadding,
        appRouter = appRouter,
        viewModel = notesViewModel,
    )
}

@Composable
internal fun UpdatedTopLevelRouteContent("""
if anchor in s and 'AppNotesRoute' not in s:
    wr(p, s.replace(anchor, insert, 1))
    print('notes route mounted in the bookmarks tab')
elif 'AppNotesRoute' in s:
    print('note: notes route already mounted')
else:
    print('WARN: MainShellScene anchor missing')

# 4. keep the panel-local reading-source language preset working on the details page
p = K + 'details/ui/DetailsViewModel.kt'
s = rd(p)
old = """    private val activeSourcePreset = settings.observeAsFlow(
        AppSettings.KEY_ACTIVE_SOURCE_PRESET_ID,
    ) {
        activeSourcePresetId
    }.mapLatest { presetId ->"""
new = """    /**
     * The preset that narrows the reading-source panel: a preset pinned in this panel
     * ([ReadingSearchScopeFilterUiState.languagePresetId]) wins, otherwise the global
     * browsing preset applies. Only read, never written.
     */
    private val effectiveReadingSearchPresetId: Flow<Long> = combine(
        settings.observeAsFlow(AppSettings.KEY_ACTIVE_SOURCE_PRESET_ID) {
            activeSourcePresetId
        },
        readingSearchScopeFilters.map { it.languagePresetId },
    ) { globalPresetId, localPresetId ->
        localPresetId ?: globalPresetId
    }.distinctUntilChanged()

    private val activeSourcePreset = effectiveReadingSearchPresetId.mapLatest { presetId ->"""
if old in s:
    wr(p, s.replace(old, new, 1))
    print('reading-source language preset restored on the details page')
elif 'effectiveReadingSearchPresetId' in s:
    print('note: reading-source preset already restored')
else:
    print('WARN: DetailsViewModel anchor missing')


# 2.5.8: the Tsundoku novel repository (new upstream file) uses the deleted novel HTML normalizer.
# Novels are unsupported in this build, so plain text is passed through unchanged.
p = K + 'tsundoku/TsundokuNovelRepository.kt'
if os.path.exists(p):
    t = rd(p)
    t = t.replace('import org.skepsun.kototoro.reader.novel.NovelHtmlNormalizer\n', '')
    t = t.replace('NovelHtmlNormalizer.fromPlainText(part)', 'part')
    assert 'NovelHtmlNormalizer' not in t
    wr(p, t)
    print('tsundoku novel repository: normalizer reference removed')

# 2.6.3 added a super-resolution output-quality preference whose bounds come from the
# reader's super-resolution manager, which this build drops with the upscaling pipeline.
# Nothing else reads the preference, so keep it with the same numbers written inline.
p = K + 'core/prefs/AppSettings.kt'
if os.path.exists(p):
    s = rd(p)
    before = s
    for name, value in (
        ('DEFAULT_OUTPUT_QUALITY', '92'),
        ('MIN_OUTPUT_QUALITY', '70'),
        ('MAX_OUTPUT_QUALITY', '100'),
    ):
        s = s.replace('org.skepsun.kototoro.reader.domain.ReaderSuperResolutionManager.' + name, value)
    if s != before:
        wr(p, s)
        print('super-resolution quality preference: manager constants inlined')

# 2.6.4 added two reader switches, slider page preview and the break reminder, whose
# features live in upstream's reader; this build runs the fork's reader instead, so both
# switches would sit in the settings doing nothing. Drop the two rows.
p = K + 'settings/compose/ReaderSettingsScreen.kt'
if os.path.exists(p):
    s = rd(p)
    a = "            SettingsSwitchPreference(\n                title = stringResource(R.string.reader_slider_preview),"
    b = "            SettingsSwitchPreference(\n                title = stringResource(R.string.reader_multitask),"
    i, j = s.find(a), s.find(b)
    if 0 <= i < j:
        wr(p, s[:i] + s[j:])
        print('dropped the slider-preview and break-reminder reader switches')
    else:
        print('note: the 2.6.4 reader switches were not found in', p)

# report leftovers
for dp, dn, fn in os.walk('app/src/main'):
    for f in fn:
        if not f.endswith('.kt'): continue
        fp = os.path.join(dp, f)
        t = rd(fp)
        for sym in ('PendingRemoteTranslationConsent', 'RemoteTranslationConsentDialog', 'evaluateRemoteTranslationConsent', 'isRemoteTranslationAllowed', 'TranslateVisibilityRequest'):
            if sym in t:
                print('LEFT', sym, fp)


# KoTo Lite: never look for upstream app updates (no update badge, no update prompt)
p = K + 'core/github/AppUpdateRepository.kt'
t = rd(p)
old = 'return BuildConfig.BUILD_TYPE != BUILD_TYPE_RELEASE || appValidator.isOriginalApp.getOrNull() == true'
assert old in t, 'update check anchor missing'
t = t.replace(old, 'return false', 1)
wr(p, t)
print('app update check disabled')
# 2.6.1: upstream added novel-only files under reader/novel that the manga-only merge
# never saw (they did not exist in the fork's base). Novels are not part of this build,
# so drop them instead of letting them reference deleted novel classes.
for rel in (
    'reader/novel/NovelTranslationStyle.kt',
    'reader/novel/compose/NovelTtsScrollHelper.kt',
    'reader/novel/tts/engine/SystemTextToSpeech.kt',
):
    p = K + rel
    if os.path.exists(p):
        os.remove(p)
        print('removed novel-only file', rel)
# 2.6.0 split the reader quick sheet into Page / Navigate / Options. This build keeps the
# fork's reader and its single sheet, so the split's screen is dropped: it calls sheet APIs
# (initialDestination, expandToThreeQuarter, ReaderScopeBadge) that this reader does not have.
# 2.6.0's full-page comparison and 1:1 inspect view: its helpers live in upstream's
# colour-correction editor, which this build keeps from the fork.
for rel in (
    K + 'reader/ui/colorfilter/ReaderComparisonInspectDialog.kt',
):
    if os.path.exists(rel):
        os.remove(rel)
        print('removed 2.6.x reader comparison dialog', rel)
for rel in (
    'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/reader/ui/compose/ReaderDestinationOptionsSheet.kt',
):
    if os.path.exists(rel):
        os.remove(rel)
        print('removed 2.6.x reader sheet file', rel)
for rel in (
    'app/src/test/kotlin/org/skepsun/kototoro/reader/novel/NovelTranslationStyleTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/reader/novel/compose/NovelTtsScrollHelperTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/video/player/PlaybackMediaSourceTest.kt',
):
    if os.path.exists(rel):
        os.remove(rel)
        print('removed novel/video-only test', rel)

# 2.6.x replaced the per-corner badge strings; the fork's settings search still lists them.
_badge_search = 'app/src/main/kotlin/org/skepsun/kototoro/settings/search/SettingsSearchHelper.kt'
if os.path.exists(_badge_search):
    _t = rd(_badge_search)
    _block = '        addAppearanceItems(listOf(\n            "badges_top_left" to R.string.badge_top_left,\n            "badges_top_right" to R.string.badge_top_right,\n            "badges_bottom_left" to R.string.badge_bottom_left,\n            "badges_bottom_right" to R.string.badge_bottom_right,\n        ), SettingsDestination.AppearanceBadgesSettings, R.string.badges_in_lists)\n'
    if _block in _t:
        wr(_badge_search, _t.replace(_block, '', 1))
        print('dropped cover-badge settings search entries')
    else:
        print('note: cover-badge settings search block not found')
