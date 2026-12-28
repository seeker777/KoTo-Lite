#!/usr/bin/env python3
"""KoTo Lite r9: force a fresh image subtree when the translated page arrives, and make the
diagnostic trail say whether the rendered pixels exist and whether the reader drew them.

r8 proved the pipeline end to end (request, OCR, translate, cache hit, done with blocks) while the
reader still painted the original page. Two things can still be wrong after that: the image
subtree keeps the original source when the uri changes, or the rendered file is not what we think
it is. r9 addresses the first by re-keying the image on the translated uri, and answers the
second from the device: the trail now reports the rendered size and how many block centers
actually changed, whether the reader drew the translated uri, and any load error for it.
"""
import sys

VM = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateViewModel.kt'
PAGE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderPageComponents.kt'
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
STORE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateStore.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r9: ' + message)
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


# 1. (the render measurement moved into TranslateRunner in r10)

# 2. the reader reports whether it drew the translated uri, and any load error for it
rep(PAGE,
    '    val translatedPageUri = (translateState.value as? TranslateState.Done)?.imageUri\n',
    '    val translatedPageUri = (translateState.value as? TranslateState.Done)?.imageUri\n'
    '    LaunchedEffect(page.id, translatedPageUri) {\n'
    '        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(\n'
    '            "draw page=${page.id} " + if (translatedPageUri != null) "trans" else "orig" +\n'
    '                " state=${translateState.value::class.simpleName}",\n'
    '        )\n'
    '    }\n')

# 3. a new uri gets a new image subtree: the image state must not survive the swap
rep(PAGE,
    '            is ComposeReaderImageState.OriginalReady -> PagedReaderImage(\n'
    '                uri = translatedPageUri ?: value.original,\n',
    '            is ComposeReaderImageState.OriginalReady -> androidx.compose.runtime.key(translatedPageUri) {\n'
    '                PagedReaderImage(\n'
    '                uri = translatedPageUri ?: value.original,\n')

rep(PAGE,
    '                onImageError = { renderError = it },\n'
    '                pageAlignment = pageAlignment,\n'
    '                modifier = Modifier.fillMaxSize(),\n'
    '            )\n'
    '            is ComposeReaderImageState.Enhancing -> PagedReaderImage(\n',
    '                onImageError = {\n'
    '                    if (translatedPageUri != null) {\n'
    '                        org.skepsun.kototoro.reader.mangatranslate.TranslateStore\n'
    '                            .record("load error page=${page.id}: ${it.message}")\n'
    '                    }\n'
    '                    renderError = it\n'
    '                },\n'
    '                pageAlignment = pageAlignment,\n'
    '                modifier = Modifier.fillMaxSize(),\n'
    '                )\n'
    '            }\n'
    '            is ComposeReaderImageState.Enhancing -> PagedReaderImage(\n')

# 4. the trail keeps more lines now that every page reports draw and render
rep(STORE, 'while (trail.size > 14) trail.removeFirst()', 'while (trail.size > 24) trail.removeFirst()')

# 5. the settings line shows the translated file behind each done page
rep(SETTINGS,
    '                    pages.joinToString("\\n") { (id, state) -> "page $id: ${state.label()}" }\n',
    '                    pages.joinToString("\\n") { (id, state) ->\n'
    '                        val file = (state as? '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done)?.imageUri\n'
    '                        val suffix = if (file == null) {\n'
    '                            ""\n'
    '                        } else {\n'
    '                            val f = java.io.File(file.path ?: "")\n'
    '                            " file=${f.name} exists=${f.exists()} bytes=${f.length()}"\n'
    '                        }\n'
    '                        "page $id: ${state.label()}$suffix"\n'
    '                    }\n')

# 6. versionCode 1294 (r8) -> 1295
rep(GRADLE, '\t\tversionCode = 1294', '\t\tversionCode = 1295')

print('r9: image subtree re-keyed on the translated uri, render and draw trail, versionCode 1295')
