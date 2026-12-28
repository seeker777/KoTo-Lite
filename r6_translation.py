#!/usr/bin/env python3
"""KoTo Lite r6: English to Arabic page translation.

Adds a self-contained translator (keyless Google Lens OCR plus Google Translate) and wires it
into the reader's existing translation entry points, which the manga-only fork had stubbed out.
Translation stays off until it is switched on in its own settings screen.
"""
import os
import shutil
import sys

SRC = 'lite/r6src'
PKG = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate'
PAGE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderPageComponents.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderScreenRoot.kt'
ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderActivity.kt'
MANIFEST = 'app/src/main/AndroidManifest.xml'
GRADLE = 'app/build.gradle'


def die(message):
    print('r6: ' + message)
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


# 1. the package itself
source_dir = os.path.join(SRC, PKG)
if not os.path.isdir(source_dir):
    die('missing source tree ' + source_dir)
os.makedirs(PKG, exist_ok=True)
copied = 0
for name in sorted(os.listdir(source_dir)):
    if name.endswith('.kt'):
        shutil.copyfile(os.path.join(source_dir, name), os.path.join(PKG, name))
        copied += 1
print('r6: copied %d kotlin files into %s' % (copied, PKG))

# 2. ComposeReaderPage: translate the page it shows and swap in the translated image
rep(PAGE, 'import androidx.compose.runtime.Composable\n',
    'import androidx.compose.runtime.Composable\n'
    'import androidx.hilt.navigation.compose.hiltViewModel\n'
    'import org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder\n'
    'import org.skepsun.kototoro.reader.mangatranslate.TranslateState\n'
    'import org.skepsun.kototoro.reader.mangatranslate.TranslateViewModel\n')

page_body = '''    val translateViewModel: TranslateViewModel = hiltViewModel()
    val translateState = translateViewModel.stateFor(page.id).collectAsStateWithLifecycle()
    val translatedPageUri = (translateState.value as? TranslateState.Done)?.imageUri
    LaunchedEffect(page.id, isPageVisible) {
        if (isPageVisible && !page.isChapterBreak && translateViewModel.isEnabled() && translateViewModel.isAuto()) {
            val contentPage = page.toContentPage()
            translateViewModel.request(contentPage)
            translateViewModel.prefetchNext(ReaderPageListHolder.pages, contentPage)
        }
    }
'''
rep(PAGE, '    if (page.isChapterBreak) {\n', page_body + '    if (page.isChapterBreak) {\n')

rep(PAGE,
    '            is ComposeReaderImageState.OriginalReady -> PagedReaderImage(\n'
    '                uri = value.original,\n',
    '            is ComposeReaderImageState.OriginalReady -> PagedReaderImage(\n'
    '                uri = translatedPageUri ?: value.original,\n')

# 3. the reader publishes its page list so the translator can preload the next pages
rep(ROOT, '    CompositionLocalProvider(LocalChapterBreakHandler provides chapterBreakHandler) {\n',
    '    org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.pages = content.pages\n'
    '    CompositionLocalProvider(LocalChapterBreakHandler provides chapterBreakHandler) {\n')

# 4. ReaderActivity: view model, tool callbacks, visibility, settings screen
rep(ACTIVITY, '    private val bookmarksViewModel: BookmarksViewModel by viewModels()\n',
    '    private val bookmarksViewModel: BookmarksViewModel by viewModels()\n'
    '    private val translateViewModel: '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateViewModel by viewModels()\n')

rep(ACTIVITY,
    '                translateRequestedVisible = false,\n'
    '                translateContextualVisible = false,\n',
    '                translateRequestedVisible = isTranslationEnabled(),\n'
    '                translateContextualVisible = isTranslationEnabled(),\n')

rep(ACTIVITY,
    '        viewModel.readerControls\n'
    '            .onEach { controls -> composeReaderController.updateActions { copy(controls = controls) } }\n'
    '            .launchIn(lifecycleScope)\n',
    '        viewModel.readerControls\n'
    '            .onEach { controls -> composeReaderController.updateActions { copy(controls = controls) } }\n'
    '            .launchIn(lifecycleScope)\n'
    '        org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.enabledFlow\n'
    '            .onEach { enabled ->\n'
    '                composeReaderController.updateActions {\n'
    '                    copy(translateRequestedVisible = enabled, translateContextualVisible = enabled)\n'
    '                }\n'
    '            }\n'
    '            .launchIn(lifecycleScope)\n')

rep(ACTIVITY, '                    onTranslation = {},\n',
    '                    onTranslation = { translateViewModel.toggle(viewModel.getCurrentPage()) },\n'
    '                    onRetranslatePage = { translateViewModel.retranslate(viewModel.getCurrentPage()) },\n'
    '                    onRetryFailedTranslations = { translateViewModel.retranslate(viewModel.getCurrentPage()) },\n'
    '                    onRetranslateChapter = {\n'
    '                        viewModel.getCurrentPage()?.let { current ->\n'
    '                            translateViewModel.retranslateChapter(\n'
    '                                org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.pages,\n'
    '                                current,\n'
    '                            )\n'
    '                        }\n'
    '                    },\n'
    '                    onTranslationSettings = { openTranslationSettings() },\n')

rep(ACTIVITY, '                    onTranslate = {},\n',
    '                    onTranslate = { translateViewModel.toggle(viewModel.getCurrentPage()) },\n')

rep(ACTIVITY, '    override fun onTranslateClick() = Unit\n',
    '    private fun isTranslationEnabled(): Boolean =\n'
    '        org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(this)\n'
    '\n'
    '    private fun openTranslationSettings() {\n'
    '        startActivity(\n'
    '            Intent(\n'
    '                this,\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateSettingsActivity::class.java,\n'
    '            ),\n'
    '        )\n'
    '    }\n'
    '\n'
    '    override fun onTranslateClick() {\n'
    '        translateViewModel.toggle(viewModel.getCurrentPage())\n'
    '    }\n')

rep(ACTIVITY, '    override fun onTranslateLongClick(): Boolean = false\n',
    '    override fun onTranslateLongClick(): Boolean {\n'
    '        openTranslationSettings()\n'
    '        return true\n'
    '    }\n')

rep(ACTIVITY,
    '                        org.skepsun.kototoro.reader.ui.compose.design.ReaderControlDestination.TRANSLATION -> Unit\n',
    '                        org.skepsun.kototoro.reader.ui.compose.design.ReaderControlDestination.TRANSLATION -> {\n'
    '                            translateViewModel.toggle(viewModel.getCurrentPage())\n'
    '                        }\n')

# 5. the settings screen itself
rep(MANIFEST, '\t\t<activity\n\t\t\tandroid:name="org.skepsun.kototoro.reader.ui.ReaderActivity"\n',
    '\t\t<activity\n'
    '\t\t\tandroid:name="org.skepsun.kototoro.reader.mangatranslate.TranslateSettingsActivity"\n'
    '\t\t\tandroid:exported="false" />\n'
    '\t\t<activity\n'
    '\t\t\tandroid:name="org.skepsun.kototoro.reader.ui.ReaderActivity"\n')

# 6. ML Kit text recognition, unbundled: the model comes through Play Services, so the APK grows
# by well under a megabyte instead of the eleven the bundled pipeline costs
rep(GRADLE, '\timplementation libs.okhttp\n',
    '\timplementation libs.okhttp\n'
    '\timplementation "com.google.android.gms:play-services-mlkit-text-recognition:19.0.2"\n')

# 7. versionCode 1291 (r5) -> 1292
rep(GRADLE, '\t\tversionCode = 1291', '\t\tversionCode = 1292')

print('r6: translation wired in, versionCode 1292')
