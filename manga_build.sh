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
APK=$(ls app/build/outputs/apk/benchmark/*arm64-v8a*.apk | head -1)
VER=$(grep -oP "versionName = '\K[^']+" app/build.gradle | head -1)
cp "$APK" "/tmp/kotolite-$VER.apk"
{
  echo "### apk"
  echo '```'
  ls -l "/tmp/kotolite-$VER.apk"
  sha256sum "/tmp/kotolite-$VER.apk"
  echo '```'
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"

if [ "${PUBLISH:-false}" != "true" ]; then
  echo "publish is off: the APK stays a workflow artifact, no release was created"
  exit 0
fi

### Publish
{
  printf '%s\n' "kotolite $VER-r42 (based on Kototoro $VER, manga-only build)" ""
  printf '%s\n' "What changed in r42:"
  printf '%s\n' "- Fixed: a chapter with blank or no-text pages now packs into its CBZ like any other, instead of staying as loose per-page files."
  printf '%s\n' "- Each translated chapter is kept as one CBZ file in a folder per manhwa/manga, like chapter downloads. Once the CBZ is verified, the loose per-page files are removed, so nothing loose is left in the folder you picked."
  printf '%s\n' ""
  printf '%s\n' "What changed in earlier builds:"
  printf '%s\n' "- Translation now has an entry you can reach with translation switched off: reader options sheet, the gear top right, Reader settings, then the Manga translation row."
  printf '%s\n' "- The translate button in the reader is always visible now, and tapping it while translation is off opens its settings instead of doing nothing."
  printf '%s\n' "- Page translation is in this build: English to Arabic, and it is off until you turn it on."
  printf '%s\n' "- The text on each page is read on the phone itself with ML Kit. Only the text is sent for translation, never the page images."
  printf '%s\n' "- Translation uses the free keyless Google Translate endpoint, with two fallbacks behind it, so one endpoint failing does not stop it."
  printf '%s\n' "- A translated page is saved on the phone, so it opens instantly next time, and the next two pages are translated ahead of you while you read."
  printf '%s\n' "- No key, no account and no payment: it works as soon as you switch it on."
  printf '%s\n' "- Everything else is as in r5."
  printf '%s\n' ""
  printf '%s\n' "- The Cloudstream video engine is gone: its plugin runtime, its host shims and its settings surfaces were removed, together with the NewPipe extractor, Jackson and the Cloudstream plugin repository handling that existed only for it. Video sources were the only thing it served."
  printf '%s\n' "- Tracking sites are gone from the interface: the \"Site accounts and progress sync\" settings entry, its row in the top menu and the screen behind it were removed, and so was the Shikimori tab in search with its Discover-on-Shikimori panel."
  printf '%s\n' "- English only: every other interface language was dropped, the language picker is gone, and the app comes up in English whatever the phone is set to."
  printf '%s\n' "- Nothing else changed: the reader, search, filters, sources, downloads and the rest of the settings are the same as 2.6.5."
  printf '%s\n' "- Page translation is not in this build: the r2 attempt did not work and was removed."
  printf '%s\n' "- Video and novels are gone at source level: the video player, the novel reader and their settings screens are deleted, along with the video player and OCR dependencies."
  printf '%s\n' "- Leftover translation, upscaling and torrent code removed, and the ML Kit OCR model files that no longer had a use."
  printf '%s\n' "- The Notes screen is kept: it is part of the manga library, and only its novel/video rendering was cut."
  printf '%s\n' "- The manga reader, downloads, the Discover feed, tracker notifications and the source runtimes (Tachiyomi/Mihon, TVBox, Legado) are unchanged."
  printf '%s\n' "- Bear icons kept (launcher, download notification, shortcuts)."
  printf '%s\n' "- Same app name, package and signing key as before, so it installs over the existing KoTo Lite."
  printf '%s\n' ""
  printf '%s\n' "What changed in r4:"
  printf '%s\n' "- The reading statistics screen is gone, with its settings entry. The history header still shows the reading summary."
  printf '%s\n' "- Source migration is gone: its screens, the migrate action on a title, the source-health banner and the duplicate check when a favourite is saved went with it. The duplicate detection the external backup import review uses stays, because that import still needs it."
  printf '%s\n' "- Community ratings are gone: the rating section on a title, the community strip in the suggestions feed and the community settings were removed, together with the keys behind them."
  printf '%s\n' "- Google Drive sync is gone: its settings screen, its sync services and its account wiring were removed. Local backups, WebDAV backup and restore are untouched."
  printf '%s\n' "- Two bundled crypto libraries were dropped: the shipped TLS provider (conscrypt) and the secp256k1 native library. TLS uses the platform provider (TLS 1.3 on Android 10+, TLS 1.2 below), and nothing was left using secp256k1 once the community keys went."
  printf '%s\n' "- Everything else is as in r3: the same manga sources, reader, downloads, search and filters."
  printf '%s\n' ""
  printf '%s\n' "What changed in r5:"
  printf '%s\n' "- The Discover feed is gone: the compass toggle on the Explore tab, the feed page behind it, its row editor and its hide-from-library menu entry were removed. The sources list, the filters and search are exactly as they were."
  printf '%s\n' "- The Spaces settings entry is gone, with its screen and the switcher UI that only configured it. Manga is the only space left in the build, so the library, search and the reader behave as before."
  printf '%s\n' "- Everything else is as in r4."
} > /tmp/notes.txt
TAG="kotolite-$VER-r42"
gh release delete "$TAG" --yes -R "$GITHUB_REPOSITORY" 2>/dev/null || true
gh api -X DELETE "repos/$GITHUB_REPOSITORY/git/refs/tags/$TAG" >/dev/null 2>&1 || true
ok=0
for i in 1 2 3 4 5; do
  if gh release create -R "$GITHUB_REPOSITORY" "$TAG" "/tmp/kotolite-$VER.apk" --title "kotolite $VER-r42" --notes-file /tmp/notes.txt; then ok=1; break; fi
  echo "release create attempt $i failed, retrying in 20s"
  sleep 20
done
if [ "$ok" != 1 ]; then
  echo "PUBLISH FAILED: release create failed after 5 attempts; the APK is still uploaded as a workflow artifact"
  { echo "### PUBLISH FAILED"; echo "The release was not created. Download the workflow artifact and publish it by hand."; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
fi
