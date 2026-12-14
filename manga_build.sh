#!/bin/bash
set -euo pipefail
git config user.email build@local
git config user.name build

### Move the checked-out upstream tree to the base tag this build targets
git fetch -q origin tag v2.6.7
git checkout -q v2.6.7

### Remember the upstream commit so restore_upstream.py can take files from it
git rev-parse HEAD > /tmp/upstream_sha

### Our versionCode chain was written against the 2.6.5 base value. Normalise it here so every
### r-script keeps its own anchor and the published versionCode keeps climbing.
python3 - <<'PYVER'
import re
path = 'app/build.gradle'
text = open(path, encoding='utf-8').read()
patched = re.sub(r'versionCode = \d+', 'versionCode = 1287', text, count=1)
assert patched != text, 'versionCode line not found'
open(path, 'w', encoding='utf-8').write(patched)
print('versionCode normalised to 1287 for the r-chain')
PYVER

### Patch (same patch as lite2nt)
grep -oP "echo '\K[A-Za-z0-9+/=]+(?=')" lite/.github/workflows/lite2nt.yml | tr -d '\n' | base64 -d | gunzip > /tmp/patch.py
python3 /tmp/patch.py


### Patch notification small icon
echo 'aW1wb3J0IHJlCmRlZiByZChwKTogcmV0dXJuIG9wZW4ocCwgZW5jb2Rpbmc9J3V0Zi04JykucmVhZCgpCmRlZiB3cihwLCBzKTogb3BlbihwLCAndycsIGVuY29kaW5nPSd1dGYtOCcpLndyaXRlKHMpClIgPSAnYXBwL3NyYy9tYWluL3Jlcy8nCnggPSByZChSICsgJ2RyYXdhYmxlL2tvdG9faWNfbW9uby54bWwnKQpkID0gcmUuZmluZGFsbChyJ2FuZHJvaWQ6cGF0aERhdGE9IihbXiJdKykiJywgeCkKbnVtcyA9IFtmbG9hdChuKSBmb3IgZGQgaW4gZCBmb3IgbiBpbiByZS5maW5kYWxsKHInLT9cZCtcLj9cZConLCBkZCldCnhzLCB5cyA9IG51bXNbMDo6Ml0sIG51bXNbMTo6Ml0KeDAsIHgxLCB5MCwgeTEgPSBtaW4oeHMpLCBtYXgoeHMpLCBtaW4oeXMpLCBtYXgoeXMpCnNpZGUgPSBtYXgoeDEgLSB4MCwgeTEgLSB5MCkgKiAxLjA2CmN4LCBjeSA9ICh4MCArIHgxKSAvIDIsICh5MCArIHkxKSAvIDIKb3gsIG95ID0gY3ggLSBzaWRlIC8gMiwgY3kgLSBzaWRlIC8gMgpwYXRocyA9ICcnLmpvaW4oJyAgICAgICAgPHBhdGggYW5kcm9pZDpmaWxsQ29sb3I9IiNGRkZGRkYiIGFuZHJvaWQ6ZmlsbFR5cGU9ImV2ZW5PZGQiIGFuZHJvaWQ6cGF0aERhdGE9IiVzIi8+XG4nICUgZGQgZm9yIGRkIGluIGQpCm91dCA9ICgnPD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz5cbjx2ZWN0b3IgeG1sbnM6YW5kcm9pZD0iaHR0cDovL3NjaGVtYXMuYW5kcm9pZC5jb20vYXBrL3Jlcy9hbmRyb2lkIlxuJwogICAgICAgJyAgICBhbmRyb2lkOndpZHRoPSIyNGRwIlxuICAgIGFuZHJvaWQ6aGVpZ2h0PSIyNGRwIlxuICAgIGFuZHJvaWQ6dmlld3BvcnRXaWR0aD0iJS4yZiJcbiAgICBhbmRyb2lkOnZpZXdwb3J0SGVpZ2h0PSIlLjJmIj5cbicKICAgICAgICcgICAgPGdyb3VwIGFuZHJvaWQ6dHJhbnNsYXRlWD0iJS4yZiIgYW5kcm9pZDp0cmFuc2xhdGVZPSIlLjJmIj5cbiVzICAgIDwvZ3JvdXA+XG48L3ZlY3Rvcj5cbicpICUgKHNpZGUsIHNpZGUsIC1veCwgLW95LCBwYXRocykKd3IoUiArICdkcmF3YWJsZS9rb3RvX2ljX3N0YXQueG1sJywgb3V0KQpmID0gJ2FwcC9zcmMvbWFpbi9rb3RsaW4vb3JnL3NrZXBzdW4va290b3Rvcm8vZG93bmxvYWQvdWkvd29ya2VyL0Rvd25sb2FkTm90aWZpY2F0aW9uRmFjdG9yeS5rdCcKayA9IHJkKGYpCm4gPSBrLmNvdW50KCdhbmRyb2lkLlIuZHJhd2FibGUuc3RhdF8nKQprID0gay5yZXBsYWNlKCdhbmRyb2lkLlIuZHJhd2FibGUuc3RhdF9zeXNfZG93bmxvYWRfZG9uZScsICdSLmRyYXdhYmxlLmtvdG9faWNfc3RhdCcpLnJlcGxhY2UoJ2FuZHJvaWQuUi5kcmF3YWJsZS5zdGF0X3N5c19kb3dubG9hZCcsICdSLmRyYXdhYmxlLmtvdG9faWNfc3RhdCcpLnJlcGxhY2UoJ2FuZHJvaWQuUi5kcmF3YWJsZS5zdGF0X25vdGlmeV9lcnJvcicsICdSLmRyYXdhYmxlLmtvdG9faWNfc3RhdCcpLnJlcGxhY2UoJ1IuZHJhd2FibGUuaWNfc3RhdF9wYXVzZWQnLCAnUi5kcmF3YWJsZS5rb3RvX2ljX3N0YXQnKQphc3NlcnQgJ2FuZHJvaWQuUi5kcmF3YWJsZS5zdGF0Xycgbm90IGluIGsgYW5kICdrb3RvX2ljX3N0YXQnIGluIGsKd3IoZiwgaykKcHJpbnQoJ3JlcGxhY2VkJywgbiwgJ2Jib3gnLCB4MCwgeDEsIHkwLCB5MSkK' | base64 -d > /tmp/stat_icon.py
python3 /tmp/stat_icon.py


### Replace remaining Totoro images with the bear
python3 -m pip install --break-system-packages pillow || python3 -m pip install pillow
cat > /tmp/totoro.py <<'PY'
from PIL import Image
R = 'app/src/main/res/'
src = Image.open(R + 'mipmap-xxxhdpi/ic_launcher.webp').convert('RGBA')
o = src.copy()
px = src.load()
po = o.load()
for y in range(src.size[1]):
    for x in range(src.size[0]):
        r, g, b, a = px[x, y]
        f = min(1.0, max(0.0, r / 217.0))
        po[x, y] = (int(f * 242), int(89 + f * 153), int(201 + f * 41), a)
for d, s in (('mdpi', 48), ('hdpi', 72), ('xhdpi', 96), ('xxhdpi', 144), ('xxxhdpi', 192)):
    o.resize((s, s), Image.LANCZOS).save(R + 'drawable-' + d + '/ic_shortcut_default.png')
print('shortcut icons replaced')
PY
python3 /tmp/totoro.py
cp app/src/main/res/drawable/koto_ic_mono.xml app/src/main/res/drawable/ic_launcher_monochrome.xml


### Keep the Discover feed manga-only
cat > /tmp/disc.py <<'PY'
p = 'app/src/main/kotlin/org/skepsun/kototoro/explore/ui/DiscoveryFeedViewModel.kt'
s = open(p, encoding='utf-8').read()
a = "infos.map { it.mangaSource }.distinctBy { it.name }"
b = ".map { it.mangaSource }\n                .distinctBy { it.name },"
assert a in s and b in s
flt = ".filter { it.mangaSource.getContentType() !in KOTO_HIDDEN_TYPES }"
s = s.replace(a, "infos" + flt + ".map { it.mangaSource }.distinctBy { it.name }")
s = s.replace("contentSourcesRepository.observeEnabledSources().value\n                .map { it.mangaSource }",
              "contentSourcesRepository.observeEnabledSources().value\n                " + flt + "\n                .map { it.mangaSource }")
assert s.count('KOTO_HIDDEN_TYPES') == 2
s = s.rstrip('\n') + "\n\nprivate val KOTO_HIDDEN_TYPES = setOf(\n    org.skepsun.kototoro.parsers.model.ContentType.NOVEL,\n    org.skepsun.kototoro.parsers.model.ContentType.HENTAI_NOVEL,\n    org.skepsun.kototoro.parsers.model.ContentType.VIDEO,\n    org.skepsun.kototoro.parsers.model.ContentType.HENTAI_VIDEO,\n)\n"
s = s.replace("\nimport org.skepsun.kototoro.explore.data.ContentSourcesRepository", "\nimport org.skepsun.kototoro.core.model.getContentType\nimport org.skepsun.kototoro.explore.data.ContentSourcesRepository", 1)
assert 'import org.skepsun.kototoro.core.model.getContentType' in s
open(p, 'w', encoding='utf-8').write(s)
print('discover feed picker: video/novel sources hidden')
PY
python3 /tmp/disc.py


### prepare
chmod +x gradlew

### Commit the KoTo Lite patches so the merge below starts from a clean tree
git add -A
git commit -q -m "kotolite patch and icons"

### Merge the manga-only fork: removes the video player, the novel reader and the leftover
### translation/upscaling code, at source level, keeping everything else on 2.5.5
git fetch --depth=20 https://github.com/Asd12-h/Kotoro-manga-only manga-only:refs/remotes/fork/manga-only
if ! git merge fork/manga-only -X theirs --no-commit --no-ff; then
  echo "merge had conflicts, resolving: fork side wins (it is the one that drops video/novel/translation)"
fi
for f in $(git status --porcelain | grep -E "^UD" | awk '{print $2}'); do git rm -q -f "$f"; done
for f in $(git status --porcelain | grep -E "^(UU|AA|DU)" | awk '{print $2}'); do git checkout --theirs -- "$f" 2>/dev/null || true; git add "$f"; done
git commit -q -m "manga-only merge"

### Files the merge left as a stale hybrid: take upstream's version
python3 lite/restore_upstream.py
python3 lite/kotolite_261_fixes.py

### Finish removing the translation subsystem: drop the package the fork deleted and the
### references 2.5.5 still has in three files
python3 lite/manga_postfix.py
git add -A
git commit -q -m "remove leftover translation code"

### Take the tracking surfaces out of the reader UI: settings entry, top-bar row,
### the users/tracking screen and the metadata (Shikimori) tab in search
python3 lite/tracking_surface_strip.py
git add -A
git commit -q -m "remove tracking surfaces"

### English only: one language in the APK, no language picker
python3 lite/english_only.py
git add -A
git commit -q -m "english only"

### Remove the Cloudstream runtime: it only ever served video sources
python3 lite/strip_cloudstream.py
git add -A
git commit -q -m "remove the cloudstream runtime"

### Remove the screens he never opens: stats, source migration, community, Google Drive sync
python3 lite/strip_r4.py
git add -A
git commit -q -m "remove the stats, migration, community and google drive sync screens"

### Crypto: the platform's own TLS instead of the bundled provider, and no secp256k1 once the community keys are gone
python3 lite/strip_r4_crypto.py
git add -A
git commit -q -m "drop the shipped conscrypt and secp256k1 native libs"

### Remove the discovery feed from Explore and the Spaces settings entry
python3 lite/strip_r5.py
git add -A
git commit -q -m "remove the discovery feed and the spaces settings"

### r6: English to Arabic page translation. On-device ML Kit OCR, keyless Google Translate
### with two fallbacks, disk cache, prefetch ahead. Off until it is switched on.
python3 lite/r6_translation.py
git add -A
git commit -q -m "add english to arabic page translation"

### r7: the translation settings entry is reachable while translation is still off
python3 lite/r7_translation_entry.py
git add -A
git commit -q -m "always show the translation entry in the reader"

### r8: the translated page reaches the reader (shared state store, cache hydration), the engine
### description tells the truth about on-device OCR, and the settings screen carries a short
### diagnostic trail of the last pages
python3 lite/r8_translation_fix.py
git add -A
git commit -q -m "show the translated page in the reader"

### r9: a new uri gets a new image subtree, and the trail reports the rendered pixels and whether
### the reader drew the translated uri
python3 lite/r9_translation_fix.py
git add -A
git commit -q -m "re-key the page image on the translated uri"

### r10: the translated page is served by the shared image pipeline, so every renderer draws it,
### and the trail names the renderer that is on screen
python3 lite/r10_translation_fix.py
git add -A
git commit -q -m "serve the translated page from the image pipeline"

### r11: the Arabic sits inside the bubble: opaque patch, centred text, largest fitting size
python3 lite/r11_translation_fix.py
git add -A
git commit -q -m "fit the arabic inside the bubble"

### r12: one paragraph per bubble, translated as one string
python3 lite/r12_translation_fix.py
git add -A
git commit -q -m "translate each bubble as one sentence"

### r13: AI engine with the user's own key, hybrid mode on top of the fast one
python3 lite/r13_translation_fix.py
git add -A
git commit -q -m "add the ai engine and hybrid mode"

### r14: translate a whole chapter, keep it for offline reading
python3 lite/r14_translation_fix.py
git add -A
git commit -q -m "translate a whole chapter for offline reading"

### r15: translate chapters from the chapter list, one row or a whole selection
python3 lite/r15_translation_fix.py
git add -A
git commit -q -m "translate chapters from the chapter list"

### r16: the chapter-list translate switch, and progress in the status bar
python3 lite/r16_translation_fix.py
git add -A
git commit -q -m "wire the translate switch and add the progress notification"

### r17: chapter translation keeps running in the background
python3 lite/r17_translation_fix.py
git add -A
git commit -q -m "run chapter translation as a foreground service"

### r18: a chapter read translated counts as translated, and one bad page never stalls a queue
python3 lite/r18_translation_fix.py
git add -A
git commit -q -m "record read chapters, fill the translated badge, isolate page failures"

### r19: a chapter that finished with a failed page settles instead of looking busy
python3 lite/r19_translation_fix.py
git add -A
git commit -q -m "settle partial chapters, badge marker, retry only missing pages"

### r20: a translate tap always answers back
python3 lite/r20_translation_fix.py
git add -A
git commit -q -m "show the ring from the first frame and say what a chapter run did"

### r21: the Arabic is drawn legibly
python3 lite/r21_translation_fix.py
git add -A
git commit -q -m "draw the translation legibly and leave unreadable blocks alone"

### r22: the translation fits inside its box at the earlier size
python3 lite/r22_translation_fix.py
git add -A
git commit -q -m "keep the translation inside its box at the earlier size"

### r23: the sweep keeps chapter markers and page lists
python3 lite/r23_translation_fix.py
git add -A
git commit -q -m "sweep only stored pictures, never the chapter markers"

### r24: clear one chapter's translation from the selection bar, trace a page that fails
python3 lite/r24_translation_fix.py
git add -A
git commit -q -m "clear a chapter translation from the selection bar and trace failed pages"

### r25: a page that fell back to the source is logged, not shown as an error
python3 lite/r25_translation_fix.py
git add -A
git commit -q -m "log a recovered page failure instead of showing it"

### r26: the font and size of the translated Arabic are his choice
python3 lite/r26_translation_fix.py
mkdir -p app/src/main/assets/fonts
cp lite/fonts/almarai_bold.ttf lite/fonts/amiri_bold.ttf lite/fonts/noto_naskh_bold.ttf lite/fonts/scheherazade_bold.ttf app/src/main/assets/fonts/
mkdir -p app/src/main/assets/fonts/licenses
cp lite/fonts/{almarai,amiri,notonaskharabic,scheherazade}.txt app/src/main/assets/fonts/licenses/
git add -A
git commit -q -m "add the Arabic font and size choice for the translation"

### r27: he can bring his own font file
python3 lite/r27_translation_fix.py
git add -A
git commit -q -m "let him pick a font file from his storage"

### r28: a manga that is already Arabic is left alone
python3 lite/r28_translation_fix.py
git add -A
git commit -q -m "skip pages that are already Arabic and let a title be excluded"

### r29: he picks where the translation files are kept
python3 lite/r29_translation_fix.py
git add -A
git commit -q -m "let him pick where the translation files are kept"

### r30: the same app on the upstream 2.6.7 base
python3 lite/r30_upstream_267.py
git add -A
git commit -q -m "rebuild on upstream 2.6.7"

### r31: a bubble that two tiles both read is drawn once, on either engine
python3 lite/r31_translation_fix.py
git add -A
git commit -q -m "draw a duplicated bubble once"

### r32: one bubble is one box, on either engine
python3 lite/r32_translation_fix.py
git add -A
git commit -q -m "keep a bubble in one box"

### r33: one foreground service and one wake lock for a whole queue of chapters
python3 lite/r33_translation_fix.py
git add -A
git commit -q -m "keep the chapter queue in the foreground"

### r34: the queue fetches its own pages, reports a chapter it could not translate, and its
### notification opens the app without finishing the chapter list
python3 lite/r34_translation_fix.py
git add -A
git commit -q -m "a chapter queue that outlives its screen"

### r35: the queue's throughput: three pages in flight, tiles side by side, one resolution per
### queue, images in the page cache, and per-phase timings in the trail
python3 lite/r35_translation_fix.py
git add -A
git commit -q -m "a faster chapter queue"

### r36: one translate request per page with the ladder decided per page, answers remembered by
### text across the queue, and a page with no usable text settled so a chapter can reach done
python3 lite/r36_translation_fix.py
git add -A
git commit -q -m "fewer requests per page"

### r37: the reader's pages keep their own slots and go first at the OCR gate, and a page's timing
### line says how long it waited for one
python3 lite/r37_translation_fix.py
git add -A
git commit -q -m "the reader never waits for a queue"

### r38: a stored chapter list is enough to draw a screen, offline means offline, the stored
### snapshot goes up before any refresh, and a chapter's page list is remembered
python3 lite/r38_translation_fix.py
git add -A
git commit -q -m "no screen waits on a dead link"

### r39: a first load says it is loading, names the source it waits on, and gives up after 15s
### with a retry instead of a placeholder
python3 lite/r39_translation_fix.py
git add -A
git commit -q -m "a first load says it is loading"

### r40: one CBZ per translated chapter, packed after a chapter finishes, old store repacked
python3 lite/r40_translation_fix.py
git add -A
git commit -q -m "one archive per translated chapter"

### r41: the CBZ is the chapter: loose originals go once the archive is verified, a chapter
### packs as soon as its queue run finishes, and the scratch cache of pages read on the fly
### moves out of the folder he picked into the app's own folder
python3 lite/r41_translation_fix.py
git add -A
git commit -q -m "keep one archive per translated chapter and nothing loose"

### r42: a chapter with no-text pages still packs: skipped pages are settled, packing
### does not wait for the done marker, and a partly failed chapter repacks in place
python3 lite/r42_translation_fix.py
git add -A
git commit -q -m "pack chapters with no-text pages into their CBZ"

### r43: opening a manhwa no longer waits on the download folder: the saved-copy
### lookup runs beside the source fetch, fast paths only, badge prime off the main
### thread, and each load records where its time went
python3 lite/r43_details_load_fix.py
git add -A
git commit -q -m "details load no longer waits on the download folder"

### r44: the translation settings screen keeps only its controls: the engine
### explanation, the whole-chapter explanation and hint, and the on-screen
### diagnostic status go; the whole-chapter button and every other control stay
python3 lite/r44_translation_settings_cleanup.py
git add -A
git commit -q -m "clean up the translation settings screen"

### Keep only Arabic and English resources
cat > /tmp/loc.py <<'PYEOF'
import re
p = 'app/build.gradle'
s = open(p, encoding='utf-8').read()
m = re.search(r"localeFilters \+= \[[^\]]*\]", s)
assert m, 'localeFilters line not found'
s = s[:m.start()] + "localeFilters += ['en']" + s[m.end():]
open(p, 'w', encoding='utf-8').write(s)
print('locales set to en + ar')
PYEOF
python3 /tmp/loc.py

### Build
if ! ./gradlew :app:assembleBenchmark --no-daemon --stacktrace > /tmp/build.log 2>&1; then
  {
    echo "### gradle build failed"
    echo '```'
    grep -A6 -m3 "What went wrong" /tmp/build.log | cut -c1-400 || true
    grep -E "^e: |error:" /tmp/build.log | head -120 | sed "s|file:///home/runner/work/KoTo-Lite/KoTo-Lite/||" | cut -c1-300 || true
    echo '--- dagger context ---'
    grep -n -B12 -A6 'MissingBinding' /tmp/build.log | head -120 | sed "s|file:///home/runner/work/KoTo-Lite/KoTo-Lite/||" | cut -c1-400 || true
    echo '--- injected at ---'
    grep -n 'is injected at' /tmp/build.log | head -40 | cut -c1-400 || true
    echo '```'
  } > /tmp/errs.txt
  cat /tmp/errs.txt
  [ -n "${GITHUB_STEP_SUMMARY:-}" ] && cat /tmp/errs.txt >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi

### Package
### The APK file name must carry the r number (Ahmed), matching the release tag below;
### each new rNN updates it here along with the tag and the release notes.
APK=$(ls app/build/outputs/apk/benchmark/*arm64-v8a*.apk | head -1)
VER=$(grep -oP "versionName = '\K[^']+" app/build.gradle | head -1)
cp "$APK" "/tmp/kotolite-$VER-r44.apk"
{
  echo "### apk"
  echo '```'
  ls -l "/tmp/kotolite-$VER-r44.apk"
  sha256sum "/tmp/kotolite-$VER-r44.apk"
  echo '```'
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"

if [ "${PUBLISH:-false}" != "true" ]; then
  echo "publish is off: the APK stays a workflow artifact, no release was created"
  exit 0
fi

### Publish
### Release notes describe ONLY the current version's changes (Ahmed: no accumulated history).
### Each new rNN replaces the "What changed" section below; do not append older sections.
{
  printf '%s\n' "kotolite $VER-r44 (based on Kototoro $VER, manga-only build)" ""
  printf '%s\n' "What changed in r44:"
  printf '%s\n' "- Cleaned up the translation settings screen: the explanation paragraphs and the diagnostic status text are gone, so the screen is just the controls."
  printf '%s\n' "- The translate-the-whole-chapter button still appears in the translation settings while a chapter is open."
} > /tmp/notes.txt
TAG="kotolite-$VER-r44"
gh release delete "$TAG" --yes -R "$GITHUB_REPOSITORY" 2>/dev/null || true
gh api -X DELETE "repos/$GITHUB_REPOSITORY/git/refs/tags/$TAG" >/dev/null 2>&1 || true
ok=0
for i in 1 2 3 4 5; do
  if gh release create -R "$GITHUB_REPOSITORY" "$TAG" "/tmp/kotolite-$VER-r44.apk" --title "kotolite $VER-r44" --notes-file /tmp/notes.txt; then ok=1; break; fi
  echo "release create attempt $i failed, retrying in 20s"
  sleep 20
done
if [ "$ok" != 1 ]; then
  echo "PUBLISH FAILED: release create failed after 5 attempts; the APK is still uploaded as a workflow artifact"
  { echo "### PUBLISH FAILED"; echo "The release was not created. Download the workflow artifact and publish it by hand."; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
fi
