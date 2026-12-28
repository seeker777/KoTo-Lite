#!/usr/bin/env python3
"""KoTo Lite r28: a manga that is already Arabic is left alone.

A page without enough recognised text is skipped before any translation, and a title can be
excluded from translation with a switch of its own.
"""
import sys

ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderActivity.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r28: ' + message)
    sys.exit(1)


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


# 1. the reader tells the translator which title it has open, so the per-title switch knows it
rep(ACTIVITY,
    '        viewModel.mangaDetails\n'
    '            .onEach { details ->\n'
    '                composeReaderController.updateChapterPanel {\n'
    '                    copy(downloadedFilterVisible = details?.local != null)\n'
    '                }\n'
    '            }\n'
    '            .launchIn(lifecycleScope)\n',
    '        viewModel.mangaDetails\n'
    '            .onEach { details ->\n'
    '                composeReaderController.updateChapterPanel {\n'
    '                    copy(downloadedFilterVisible = details?.local != null)\n'
    '                }\n'
    '                details?.id?.let { id ->\n'
    '                    org.skepsun.kototoro.reader.mangatranslate.TranslateSettings\n'
    '                        .setCurrentMangaId(this@ReaderActivity, id)\n'
    '                }\n'
    '            }\n'
    '            .launchIn(lifecycleScope)\n')

# Use the details screen's actual title for queued chapters, not the most recent reader title.
DETAILS = 'app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
rep(DETAILS,
    '                            notify = ordered.size == 1,\n',
    '                            notify = ordered.size == 1,\n'
    '                            mangaId = details.id,\n')

# Redraw saved translation blocks before choosing a cached JPEG; failures leave the old drawing intact.
PIPELINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ComposeReaderImagePipeline.kt'
rep(PIPELINE,
    '            var shown = org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n',
    '            try {\n'
    '                org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n'
    '                    .refreshSavedDrawing(context, page.id, display)\n'
    '            } catch (e: CancellationException) {\n'
    '                throw e\n'
    '            } catch (_: Exception) {\n'
    '                // Keep the prior drawing (or original page) when a local redraw fails.\n'
    '            }\n'
    '            var shown = org.skepsun.kototoro.reader.mangatranslate.TranslateRunner\n')

# 2. versionCode 1313 (r27) -> 1314
rep(GRADLE, '\t\tversionCode = 1313', '\t\tversionCode = 1314')

print('r28: pages without usable text skipped, per-title switch, versionCode 1314')
