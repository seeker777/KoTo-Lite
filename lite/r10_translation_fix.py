#!/usr/bin/env python3
"""KoTo Lite r10: the reader draws the translated page through the shared image pipeline.

The r9 trail showed no page composition at all for the page on screen, so the reader he uses is one
of the scene hosts, and the swap in ComposeReaderPage never runs there. Every renderer, scene hosts
included, takes the page image from ComposeReaderImagePipeline, so r10 hands the translated file
out from there: the page is drawn translated wherever it is drawn from, and when a translation
lands for a page that is already on screen the pipeline emits the new uri on the same flow.
The page is also translated from there, so no composable has to fire the request.
"""
import sys

PIPELINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt'
ROOT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderScreenRoot.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r10: ' + message)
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


# 0. the pipeline needs the grace window and the first-match helper
rep(PIPELINE, 'import kotlinx.coroutines.flow.firstOrNull\n',
    'import kotlinx.coroutines.flow.first\nimport kotlinx.coroutines.flow.firstOrNull\n')
rep(PIPELINE, 'import kotlinx.coroutines.withContext\n',
    'import kotlinx.coroutines.withContext\nimport kotlinx.coroutines.withTimeoutOrNull\n')

# 1. the pipeline hands out the translated file for a page, and re-emits when a translation lands
rep(PIPELINE,
    '        try {\n'
    '            val display = task.await()\n'
    '            val isAnimated = display.isFileUri() && metadataCache.isAnimated(display.toString(), refresh = force) {\n'
    '                withContext(Dispatchers.IO) { BitmapDecoderCompat.isAnimated(display.toFile()) }\n'
    '            }\n'
    '            val ready = ComposeReaderImageState.OriginalReady(display, isAnimated)\n'
    '            displayCache[page.readerKey] = display\n'
    '            stateCache[page.readerKey] = ready\n'
    '            send(ready)\n'
    '        } finally {\n'
    '            progressJob.cancel()\n'
    '            pageLoader.releasePageTask(page.toContentPage(), task)\n'
    '        }\n',
    '        try {\n'
    '            val display = task.await()\n'
    '            var shown = org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                .translatedUri(context, page.id)\n'
    '            if (shown == null &&\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context)\n'
    '            ) {\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .submit(context, pageLoader, page.toContentPage())\n'
    '                // Give a fresh page a moment to come back translated, so the renderer that takes\n'
    '                // the first image it is given still gets the translated one.\n'
    '                val landed = withTimeoutOrNull(1500L) {\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateStore.flow(page.id).first {\n'
    '                        it is org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done ||\n'
    '                            it is org.skepsun.kototoro.reader.mangatranslate.TranslateState.Failed\n'
    '                    }\n'
    '                }\n'
    '                shown = (landed as? '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done)?.imageUri\n'
    '            }\n'
    '            val isAnimated = shown == null && display.isFileUri() &&\n'
    '                metadataCache.isAnimated(display.toString(), refresh = force) {\n'
    '                    withContext(Dispatchers.IO) { BitmapDecoderCompat.isAnimated(display.toFile()) }\n'
    '                }\n'
    '            val ready = ComposeReaderImageState.OriginalReady(shown ?: display, isAnimated)\n'
    '            displayCache[page.readerKey] = shown ?: display\n'
    '            stateCache[page.readerKey] = ready\n'
    '            send(ready)\n'
    '        } finally {\n'
    '            progressJob.cancel()\n'
    '            pageLoader.releasePageTask(page.toContentPage(), task)\n'
    '        }\n'
    '        if (org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context)) {\n'
    '            org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                .submit(context, pageLoader, page.toContentPage())\n'
    '            org.skepsun.kototoro.reader.mangatranslate.TranslateStore.flow(page.id)\n'
    '                .collect { state ->\n'
    '                    val uri = (state as? '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done)?.imageUri\n'
    '                    if (uri != null && uri != displayCache[page.readerKey]) {\n'
    '                        val refreshed = ComposeReaderImageState.OriginalReady(uri, false)\n'
    '                        displayCache[page.readerKey] = uri\n'
    '                        stateCache[page.readerKey] = refreshed\n'
    '                        send(refreshed)\n'
    '                    }\n'
    '                }\n'
    '        }\n')

# 2. the reader keeps the renderer he chose: the pipeline now serves the scene hosts too
rep(ROOT,
    '                webtoonSceneReader = readerSettings.isExperimentalSceneReaderEnabled && !translationActive,\n'
    '                pagedSceneReader = readerSettings.isExperimentalPagedSceneReaderEnabled && !translationActive,\n',
    '                webtoonSceneReader = readerSettings.isExperimentalSceneReaderEnabled,\n'
    '                pagedSceneReader = readerSettings.isExperimentalPagedSceneReaderEnabled,\n',
    count=3)

# 3. the trail names the layout and the renderer switches, so the next screenshot needs no guessing
rep(ROOT,
    '    val translationActive = '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context)\n',
    '    val translationActive = '
    'org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.isEnabled(context)\n'
    '    androidx.compose.runtime.LaunchedEffect(layoutMode, mode, isDoublePage, translationActive) {\n'
    '        org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(\n'
    '            "root layout=$layoutMode saved=$mode double=$isDoublePage trans=$translationActive " +\n'
    '                "sceneWebtoon=${readerSettings.isExperimentalSceneReaderEnabled} " +\n'
    '                "scenePaged=${readerSettings.isExperimentalPagedSceneReaderEnabled}",\n'
    '        )\n'
    '    }\n')

# 4. versionCode 1295 (r9) -> 1296
rep(GRADLE, '\t\tversionCode = 1295', '\t\tversionCode = 1296')

print('r10: translated page served by the image pipeline, renderer named in the trail, versionCode 1296')
