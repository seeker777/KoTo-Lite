#!/usr/bin/env python3
"""KoTo Lite r7: make the translation settings reachable with translation switched off.

r6 shipped with the translate button and the settings entry both hidden until translation was
enabled, which left no way to enable it. This adds a permanent row in the reader settings and
keeps the translate button visible, opening the settings when translation is still off.
"""
import sys

ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderActivity.kt'
READER_SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/ReaderSettingsScreen.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r7: ' + message)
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


# 1. the translate button stays visible whether translation is on or off
rep(ACTIVITY,
    '                translateRequestedVisible = isTranslationEnabled(),\n'
    '                translateContextualVisible = isTranslationEnabled(),\n',
    '                translateRequestedVisible = true,\n'
    '                translateContextualVisible = true,\n')

# 2. drop the observer that used to hide the button again when translation was off
rep(ACTIVITY,
    '        org.skepsun.kototoro.reader.mangatranslate.TranslateSettings.enabledFlow\n'
    '            .onEach { enabled ->\n'
    '                composeReaderController.updateActions {\n'
    '                    copy(translateRequestedVisible = enabled, translateContextualVisible = enabled)\n'
    '                }\n'
    '            }\n'
    '            .launchIn(lifecycleScope)\n',
    '')

# 3. tapping the button while translation is off opens the settings instead of doing nothing
rep(ACTIVITY,
    '                    onTranslation = { translateViewModel.toggle(viewModel.getCurrentPage()) },\n',
    '                    onTranslation = {\n'
    '                        if (isTranslationEnabled()) {\n'
    '                            translateViewModel.toggle(viewModel.getCurrentPage())\n'
    '                        } else {\n'
    '                            openTranslationSettings()\n'
    '                        }\n'
    '                    },\n')

rep(ACTIVITY,
    '                    onTranslate = { translateViewModel.toggle(viewModel.getCurrentPage()) },\n',
    '                    onTranslate = {\n'
    '                        if (isTranslationEnabled()) {\n'
    '                            translateViewModel.toggle(viewModel.getCurrentPage())\n'
    '                        } else {\n'
    '                            openTranslationSettings()\n'
    '                        }\n'
    '                    },\n')

rep(ACTIVITY,
    '    override fun onTranslateClick() {\n'
    '        translateViewModel.toggle(viewModel.getCurrentPage())\n'
    '    }\n',
    '    override fun onTranslateClick() {\n'
    '        if (isTranslationEnabled()) {\n'
    '            translateViewModel.toggle(viewModel.getCurrentPage())\n'
    '        } else {\n'
    '            openTranslationSettings()\n'
    '        }\n'
    '    }\n')

# 4. a permanent row in the reader settings, under Reader actions
rep(READER_SETTINGS,
    '                                item {\n'
    '                                    SettingsActionPreference(\n'
    '                                        title = stringResource(R.string.reader_actions),\n'
    '                                        summary = stringResource(R.string.reader_actions_summary),\n'
    '                                        iconRes = R.drawable.ic_tap,\n'
    '                                        onClick = onReaderTapActionsClick,\n'
    '                                    )\n'
    '                                }\n',
    '                                item {\n'
    '                                    SettingsActionPreference(\n'
    '                                        title = stringResource(R.string.reader_actions),\n'
    '                                        summary = stringResource(R.string.reader_actions_summary),\n'
    '                                        iconRes = R.drawable.ic_tap,\n'
    '                                        onClick = onReaderTapActionsClick,\n'
    '                                    )\n'
    '                                }\n'
    '                                item {\n'
    '                                    SettingsActionPreference(\n'
    '                                        title = "Manga translation",\n'
    '                                        summary = "Translate pages from English to Arabic",\n'
    '                                        iconRes = R.drawable.ic_translate,\n'
    '                                        onClick = {\n'
    '                                            context.startActivity(\n'
    '                                                android.content.Intent(\n'
    '                                                    context,\n'
    '                                                    org.skepsun.kototoro.reader.mangatranslate.TranslateSettingsActivity::class.java,\n'
    '                                                ),\n'
    '                                            )\n'
    '                                        },\n'
    '                                    )\n'
    '                                }\n')

# 5. versionCode 1292 (r6) -> 1293
rep(GRADLE, '\t\tversionCode = 1292', '\t\tversionCode = 1293')

print('r7: translation settings entry is always reachable, versionCode 1293')
