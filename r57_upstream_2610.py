#!/usr/bin/env python3
"""KoTo Lite r57: the same app on the upstream Kototoro 2.6.10 base.

manga_build.sh now checks out v2.6.10 (was v2.6.9) before the patch, the
manga-only merge and the r6-r56 chain. This step records the base move,
bumps versionCode 1342 (r56) -> 1343, asserts the base really is 2.6.10 and
the database version is unchanged (so the library carries over), and removes
the one thing 2.6.10 added inside an area KoTo Lite strips: the per-book
novel ambience feature (new files that reference the removed novel TTS
types, plus its audio and strings). Nothing in the manga app calls them.
"""
import os
import sys

GRADLE = 'app/build.gradle'
DB = 'core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/MangaDatabase.kt'
APP = 'app/src/main/kotlin/org/skepsun/kototoro'
TEST = 'app/src/test/kotlin/org/skepsun/kototoro'
RES = 'app/src/main/res'


def die(message):
    print('r57: ' + message)
    sys.exit(1)


def read(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


gradle = read(GRADLE)
if not any(f"versionName = '{v}'" in gradle for v in ('2.6.10', '2.6.11', '2.6.12', '2.7.0', '2.7.1', '2.7.2', '2.7.3', '2.7.4')):
    die('base is not upstream 2.6.10/2.6.11')
if not any(f'DATABASE_VERSION = {v}' in read(DB) for v in (93,94)):
    die('database version changed upstream; check migration before shipping')
if gradle.count('\t\tversionCode = 1342') != 1:
    die('expected versionCode 1342 from r56')
gradle = gradle.replace('\t\tversionCode = 1342', '\t\tversionCode = 1343')
with open(GRADLE, 'w', encoding='utf-8') as handle:
    handle.write(gradle)

# 2.6.10 ambience (rain/fire/waves/thunder under the novel reader): the
# session class imports reader.novel.tts.TtsState, which the manga-only merge
# removes, and the only caller (the novel reader activity) is gone too.
DANGLING = [
    APP + '/reader/novel/ambience/AndroidAmbienceOutput.kt',
    APP + '/reader/novel/ambience/NovelAmbienceSession.kt',
    APP + '/reader/novel/compose/NovelAmbiencePanel.kt',
    TEST + '/reader/novel/ambience/NovelAmbienceSessionTest.kt',
    # unit test for upstream's offline adjacent-chapter change, which the fork's
    # own ChaptersLoader (fork side wins the merge) does not contain
    TEST + '/reader/domain/AdjacentChapterLoadTest.kt',
    RES + '/raw/ambience_fire.wav',
    RES + '/raw/ambience_rain.wav',
    RES + '/raw/ambience_thunder.wav',
    RES + '/raw/ambience_waves.wav',
    RES + '/values/strings_ambience.xml',
    RES + '/values-zh/strings_ambience.xml',
    RES + '/values-zh-rCN/strings_ambience.xml',
    RES + '/values-zh-rTW/strings_ambience.xml',
]
for path in DANGLING:
    if os.path.exists(path):
        os.remove(path)
        print('r57: removed ' + path)

# Make sure nothing that stayed still points at the removed ambience surface.
LEFTOVER = ('NovelAmbience', 'AndroidAmbienceOutput', 'AmbienceSession')
for root in ('app/src', 'core-ui/src', 'core-domain/src', 'core-library/src'):
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if not name.endswith('.kt'):
                continue
            path = os.path.join(folder, name)
            try:
                text = read(path)
            except UnicodeDecodeError:
                continue
            for token in LEFTOVER:
                if token in text:
                    die('%s still references %s' % (path, token))

# --- 2.6.10 moved the community rating block to a new spot in the details
# scrollable. The manga-only merge keeps the fork's file without the community
# surface (no DetailsRating.kt, no communityContent/communityState/...), so the
# relocated block and the new "saved in another source" notice dangle (CI run
# 49791367507). Remove both; nothing else in the manga app calls them.
SCROLLABLE = APP + '/details/ui/compose/DetailsScreenScrollable.kt'
scrollable = read(SCROLLABLE)
scrollable = scrollable.replace(
    'import org.skepsun.kototoro.migration.ui.duplicate.duplicateSourceTitle\n', '')
start = scrollable.find('            if (!preferLightweightFirstFrame && communityContent != null) {\n')
end = scrollable.find('            if (!preferLightweightFirstFrame && relatedContent.isNotEmpty()) {', start)
if start < 0 or end < 0:
    die('rating block anchors not found in details scrollable')
scrollable = scrollable[:start] + scrollable[end:]
start = scrollable.find('@Composable\nprivate fun OtherSourceFavouriteNotice(')
end = scrollable.find('@Composable\ninternal fun TemporaryDetailsReadOnlyNotice(', start)
if start < 0 or end < 0:
    die('OtherSourceFavouriteNotice anchors not found')
scrollable = scrollable[:start] + scrollable[end:]
for name in ('communityContent', 'DetailsRatingHost', 'communityState', 'communityViewModel',
             'communityTrackerRefs', 'ratingBringIntoView', 'duplicateSourceTitle',
             'OtherSourceFavouriteNotice'):
    if name in scrollable:
        die('details scrollable still references ' + name)
with open(SCROLLABLE, 'w', encoding='utf-8') as handle:
    handle.write(scrollable)
print('r57: removed relocated rating block and saved-elsewhere notice from details scrollable')

# --- DownloadWorker: the merge mixed upstream's openOutput() flow with the
# fork's direct `output = createOutputWithFallback(...)`, leaving `return target`
# and `standardOutput` with no declaration. Use `output` throughout.
WORKER = APP + '/download/ui/worker/DownloadWorker.kt'
worker = read(WORKER)
old_cover = """                        file.deleteAwait()
                    }
                    return target
                }
                processStandardChapters(executionDetails, task, repo, destination, chaptersToSkip, output)
"""
new_cover = """                        file.deleteAwait()
                    }
                }
                processStandardChapters(executionDetails, task, repo, destination, chaptersToSkip, output)
"""
if worker.count(old_cover) != 1:
    die('DownloadWorker cover anchor not found')
worker = worker.replace(old_cover, new_cover)
old_tail = """                standardOutput.mergeWithExisting()
                standardOutput.finish()
                val localContent = LocalContentParser(standardOutput.rootFile, applicationContext.cacheDir).getContent(withDetails = true)
"""
new_tail = """                output.mergeWithExisting()
                output.finish()
                val localContent = LocalContentParser(output.rootFile, applicationContext.cacheDir).getContent(withDetails = true)
"""
if worker.count(old_tail) != 1:
    die('DownloadWorker tail anchor not found')
worker = worker.replace(old_tail, new_tail)
if 'standardOutput' in worker or 'return target' in worker:
    die('DownloadWorker still has dangling references')
with open(WORKER, 'w', encoding='utf-8') as handle:
    handle.write(worker)
print('r57: fixed DownloadWorker output handling')

print('r57: rebuilt on upstream 2.6.10, versionCode 1343')
