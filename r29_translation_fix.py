#!/usr/bin/env python3
"""KoTo Lite r29: he picks where the translation files are kept.

The translation settings gain a storage location, picked from the phone the same way the chapter
download folder is picked, with what is already stored moved across and the app's own folder as
the way back.
"""
import sys

GRADLE = 'app/build.gradle'
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettings.kt'
CACHE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateCache.kt'
ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'


def die(message):
    print('r29: ' + message)
    sys.exit(1)


def rep(path, old, new, count=1):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text.replace(old, new))


def need(path, needle):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    if needle not in text:
        die('%s: missing %r after the r6 copy' % (path, needle))


# 1. the copied translator really carries the storage choice, the move and the settings row
need(SETTINGS, 'translate_storage_path')
need(SETTINGS, 'fun isUsableStorageRoot')
need(CACHE, 'fun relocateTo(target: File): Int')
need(ACTIVITY, 'مكان ملفات الترجمة')
need(ACTIVITY, 'pickStorageFolder')

# 2. versionCode 1314 (r28) -> 1315
rep(GRADLE, '\t\tversionCode = 1314', '\t\tversionCode = 1315')

print('r29: translation files go where he picks, versionCode 1315')
