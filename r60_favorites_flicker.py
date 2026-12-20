#!/usr/bin/env python3
"""KoTo Lite r60: favorites cover flicker (upstream Kototoro issue #1090).

Favorites pages are pre-composed (beyondViewportPageCount=1), so covers are
already loaded before a tab settles. But rememberContentCoverRequest keyed
its remember() on allowCrossfade, which flips when the page becomes active
(sharedTransitionEnabled = page == settledPage). Every card then built a
brand-new ImageRequest, Coil restarted from Loading with an empty
placeholder, and all covers blanked for a frame or two until the cache
answered -- the flash Ahmed filmed.

Fix the shared mechanism, not the screen: drop allowCrossfade from the
remember keys so a card's request stays stable for its whole lifetime
(the first crossfade value wins; a loaded cover is never re-requested
because pager activity flipped). rememberContentCoverRequest backs every
card shape (grid/list/compact/folder), so the class is covered.
sharedTransitionEnabled itself is untouched -- the cover shared transition
into Details keeps working exactly as before.

Optional placeholderMemoryCacheKey belt was skipped on purpose: no
ImageRequest.Builder usage of it exists in this tree to verify the Coil
3.4.0 API against, and the stable request removes the reload itself.
"""
import sys

P = 'app/src/main/kotlin/org/skepsun/kototoro/list/ui/compose/KototoroContentCard.kt'
OLD = 'return remember(context, coverUrl, manga.id, manga.source, allowCrossfade) {'
NEW = 'return remember(context, coverUrl, manga.id, manga.source) {'

s = open(P, encoding='utf-8').read()
if s.count(OLD) != 1:
    print(f'r60: anchor found {s.count(OLD)} times, expected 1'); sys.exit(1)
s = s.replace(OLD, NEW, 1)
# Post-conditions, both sides: flip key gone, function/request/transition intact
assert OLD not in s and NEW in s
assert 'fun rememberContentCoverRequest(' in s   # upstream 2.7 made it internal
assert 'allowCrossfade = allowCrossfade,' in s          # request still honours first value
assert '.crossfade(allowCrossfade)' in s
assert 'allowCrossfade = !sharedTransitionEnabled' in s  # callers/transition untouched
open(P, 'w', encoding='utf-8').write(s)
print('r60: cover request stable across pager activity (no favorites flicker reload)')
