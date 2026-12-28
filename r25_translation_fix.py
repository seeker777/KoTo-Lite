#!/usr/bin/env python3
"""KoTo Lite r25: a page that fell back to the source is not an error to show.

The reader shows a snackbar for every error the view model reports, and a page whose local file is
gone reports one per page even though it was recovered from the source. Those are logged in the
trail and no longer shown.
"""
import sys

ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/ReaderActivity.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r25: ' + message)
    sys.exit(1)


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


# 1. a recovered page failure is logged, not shown
rep(ACTIVITY,
    '            } else {\n'
    '                errorSnackbar.emit(error)\n'
    '            }\n'
    '        }\n',
    '            } else if (!error.isRecoveredPageFailure()) {\n'
    '                errorSnackbar.emit(error)\n'
    '            }\n'
    '        }\n')

# 2. the rule, next to the observer that uses it
rep(ACTIVITY,
    '        viewModel.onRedirectToReader.observeEvent(this) { manga ->\n',
    '        viewModel.onRedirectToReader.observeEvent(this) { manga ->\n')

rep(ACTIVITY,
    '    private fun dismissLoadingError() {\n',
    '''    /**
     * A page whose local file is gone is read from the source instead, so the failure was recovered
     * and belongs in the trail, not in a snackbar once per page.
     */
    private fun Throwable.isRecoveredPageFailure(): Boolean {
        val text = message ?: return false
        val recovered = text.contains("InputStream", ignoreCase = true) ||
            text.contains("input stream", ignoreCase = true) ||
            text.contains("No such file", ignoreCase = true) ||
            text.contains("ENOENT", ignoreCase = true)
        if (recovered) {
            org.skepsun.kototoro.reader.mangatranslate.TranslateStore.record(
                "recovered page failure: $text",
            )
        }
        return recovered
    }

    private fun dismissLoadingError() {
''')

# 3. versionCode 1310 (r24) -> 1311
rep(GRADLE, '\t\tversionCode = 1310', '\t\tversionCode = 1311')

print('r25: recovered page failures are logged, not shown, versionCode 1311')
