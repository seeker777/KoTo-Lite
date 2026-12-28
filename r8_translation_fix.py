#!/usr/bin/env python3
"""KoTo Lite r8: make the translated page actually reach the reader, and fix the engine copy.

r7 translated pages and cached them (2.1 MB on disk) but the reader kept showing the original.
Two things are fixed here:
  * the page state lives in a process-wide store (TranslateStore), so the reader cannot end up
    reading a different state map than the one the translation job writes;
  * every page composes with a cache hydration pass, so a page that is already translated on
    disk shows the translated image immediately, with no request and no state history;
  * the page request also re-fires when translation is switched on while the reader is open.
The settings screen gets the real engine description (ML Kit on device) and a short diagnostic
trail so a device report can say exactly where a page stopped.
"""
import sys

PAGE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderPageComponents.kt'
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r8: ' + message)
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


# 1. the page reads its state from the shared store, hydrates from the cache and re-fires the
#    request when translation is switched on while the reader is already open
old_block = '''    val translateViewModel: TranslateViewModel = hiltViewModel()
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

new_block = '''    val translateViewModel: TranslateViewModel = hiltViewModel()
    val translateState = org.skepsun.kototoro.reader.mangatranslate.TranslateStore
        .flow(page.id)
        .collectAsStateWithLifecycle()
    val translatedPageUri = (translateState.value as? TranslateState.Done)?.imageUri
    val translateEnabled = translateViewModel.isEnabled()
    val translateAuto = translateViewModel.isAuto()
    LaunchedEffect(page.id, isPageVisible, translateEnabled, translateAuto) {
        if (translateEnabled && !page.isChapterBreak) {
            val contentPage = page.toContentPage()
            translateViewModel.hydrate(contentPage)
            if (isPageVisible && translateAuto) {
                translateViewModel.request(contentPage)
                translateViewModel.prefetchNext(ReaderPageListHolder.pages, contentPage)
            }
        }
    }
'''
rep(PAGE, old_block, new_block)

# 2. the engine description: on-device ML Kit, only the recognized text leaves the phone
rep(SETTINGS,
    '            "المحرك: Google Lens للتعرف على النص وGoogle Translate للترجمة. مجاني ومن غير مفتاح أو حساب. " +\n'
    '                "الصفحات تتبعت لجوجل وقت الترجمة.",\n',
    '            "المحرك: التعرف على النص بيحصل على الموبايل نفسه (ML Kit)، فصورة الصفحة مش بتطلع من الجهاز. " +\n'
    '                "النص بس هو اللي بيتبعت لخدمة ترجمة مجانية على النت.",\n')

rep(SETTINGS,
    '            "Engine: keyless Google Lens OCR plus Google Translate. Free, no key, no account. " +\n'
    '                "Page images are sent to Google when a page is translated.",\n',
    '            "Engine: on-device ML Kit text recognition. Page images never leave the phone; " +\n'
    '                "only the recognized text is sent to a free translation service.",\n')

# 3. a short diagnostic trail, so a device report can say where a page stopped
rep(SETTINGS, 'import kotlinx.coroutines.Dispatchers\n',
    'import kotlinx.coroutines.Dispatchers\nimport kotlinx.coroutines.delay\n')

rep(SETTINGS,
    '        ) {\n'
    '            Text("مسح الصفحات المترجمة")\n'
    '        }\n',
    '        ) {\n'
    '            Text("مسح الصفحات المترجمة")\n'
    '        }\n'
    '        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))\n'
    '        Text("حالة آخر الصفحات", style = MaterialTheme.typography.bodyMedium)\n'
    '        var diagnostics by remember { mutableStateOf("...") }\n'
    '        LaunchedEffect(Unit) {\n'
    '            while (true) {\n'
    '                val pages = org.skepsun.kototoro.reader.mangatranslate.TranslateStore.all().takeLast(5)\n'
    '                val head = if (pages.isEmpty()) {\n'
    '                    "لا توجد صفحة اترجمت في الجلسة دي"\n'
    '                } else {\n'
    '                    pages.joinToString("\\n") { (id, state) -> "page $id: ${state.label()}" }\n'
    '                }\n'
    '                val trail = org.skepsun.kototoro.reader.mangatranslate.TranslateStore.trailText()\n'
    '                diagnostics = head + "\\n" + trail\n'
    '                delay(1000L)\n'
    '            }\n'
    '        }\n'
    '        Text(diagnostics, style = MaterialTheme.typography.bodySmall)\n')

# 4. while translation is on, read through the classic renderers: the experimental scene readers
#    draw their own assets and have no place to swap a translated page in
rep(ROOT, '    val context = LocalContext.current\n',
    '    val context = LocalContext.current\n'
    '    val translationActive = '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context)\n')

rep(ROOT,
    '                webtoonSceneReader = readerSettings.isExperimentalSceneReaderEnabled,\n'
    '                pagedSceneReader = readerSettings.isExperimentalPagedSceneReaderEnabled,\n',
    '                webtoonSceneReader = readerSettings.isExperimentalSceneReaderEnabled && !translationActive,\n'
    '                pagedSceneReader = readerSettings.isExperimentalPagedSceneReaderEnabled && !translationActive,\n',
    count=3)

# 5. versionCode 1293 (r7) -> 1294
rep(GRADLE, '\t\tversionCode = 1293', '\t\tversionCode = 1294')

print('r8: translated page reaches the reader, engine copy fixed, versionCode 1294')
