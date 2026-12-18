#!/usr/bin/env python3
"""Seams between upstream 2.6.1 and the manga-only fork that the merge left inconsistent.

1. The reader subtree comes from the fork side. Upstream's reader files are wired to
   the translation pipeline this build removes (ReaderActivity, ComposeReaderController,
   PageLoader and the compose scenes all call into it), so merging the fork's deletion of
   that pipeline into upstream's newer reader files leaves hybrids that reference helpers
   neither side defines. The fork's reader is internally consistent and translation-free.
2. MainShellScene.kt comes from upstream: the merge produced a hybrid calling view-model
   members that only upstream's version defines.
3. LocalManga.kt comes from the fork: it carries the modifiedAt field that the fork's
   LocalMangaRepository (kept by the merge) reads.
"""
import os
import subprocess
import sys

FORK = 'refs/remotes/fork/manga-only'
READER_MARKERS = ('/kototoro/reader/', '/reader-core/', '/reader-novel/')
FROM_FORK = [
    'app/src/main/kotlin/org/skepsun/kototoro/local/domain/model/LocalManga.kt',
    # Settings: the fork's activity, section list and search index match its destination enum.
    'app/src/main/kotlin/org/skepsun/kototoro/settings/SettingsActivity.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/SettingsRootSections.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/search/SettingsSearchHelper.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/DataCleanupSettingsScreen.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/PlaybackSettingsRoute.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/compose/PlaybackSettingsScreen.kt',
    # Settings: upstream's routes and destination enum carry AI/translation/torrent entries
    # whose screens this variant removes; the fork's own versions match what is left.
    'app/src/main/kotlin/org/skepsun/kototoro/settings/ReaderSettingsRoute.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/SettingsDestination.kt',
    'app/src/main/kotlin/org/skepsun/kototoro/settings/userdata/storage/DataCleanupSettingsRoute.kt',
    # Fork-only file the merge dropped: it defines MangaQuickActionId, which the fork's reader
    # options sheet uses.
    'app/src/main/kotlin/org/skepsun/kototoro/reader/ui/compose/ReaderMangaQuickActions.kt',
]
FROM_UPSTREAM = [
    # The shell and the library screens it drives are both upstream's; the local-downloads
    # card route it links to is restored from upstream alongside it.
    'app/src/main/kotlin/org/skepsun/kototoro/main/ui/compose/MainShellScene.kt',
]


def take(rev, path, must_exist=True):
    if must_exist and not os.path.exists(path):
        return False
    r = subprocess.run(['git', 'checkout', rev, '--', path], capture_output=True, text=True)
    if r.returncode != 0:
        print('could not take', rev, 'version of', path, r.stderr.strip()[:160])
        return False
    return True


def main():
    upstream_sha = ''
    if os.path.exists('/tmp/upstream_sha'):
        upstream_sha = open('/tmp/upstream_sha').read().strip()

    taken = 0
    for p in FROM_UPSTREAM:
        if upstream_sha and take(upstream_sha, p):
            taken += 1
    for p in FROM_FORK:
        if take(FORK, p, must_exist=False):
            taken += 1

    listing = subprocess.run(['git', 'ls-tree', '-r', '--name-only', FORK],
                             capture_output=True, text=True)
    if listing.returncode != 0:
        print('could not list the fork tree:', listing.stderr.strip()[:200])
        return 1
    reader = [p for p in listing.stdout.split()
              if p.endswith('.kt') and any(m in p for m in READER_MARKERS)]
    for p in reader:
        if take(FORK, p):
            taken += 1
    # NOTE: do NOT overlay the old 2.5.8 reader snapshot (lite/reader_258) here.
    # The verified 2.6.12 chain (private run #14) ran with no snapshot present, so
    # the reader is purely the fork's. The original repo still carries that stale
    # snapshot in its tree; overlaying it replaced ReaderViewModel.kt with the 2.5.8
    # version (return@FlowCollector) and r53's anchor (return@collect) failed
    # (original run #118). Ignoring any snapshot on disk keeps every repo identical.
    print('seam files taken:', taken, '(reader files from fork:', len(reader), ')')
    print('reader files restored from the 2.5.8 snapshot: 0 (snapshot overlay disabled)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
