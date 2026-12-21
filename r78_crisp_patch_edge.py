#!/usr/bin/env python3
"""KoTo Lite r78: the translated patch stops glowing outside the bubble.

Ahmed's screenshots (2026-12-21, red circles): a white patch with a blurred,
feathered glow spilling past the oval bubble onto the dark background, corners
melted. The circle shape is wrong and he wants it fixed.

Root cause, exactly: the r48 patch, unchanged since. It is drawn TWICE --
first a rounded rect reaching 1.5 * pad past the (possibly grown) text box,
with `BlurMaskFilter(max(4f, pad * 0.9f), NORMAL)`, then an opaque core
inset by half the feather. pad is 6% of the box's short side (r63), so on a
big bubble the blur alone is a wide band, and NORMAL blur spreads the fill
well past the rect's own edge in every direction. On white-in-white that was
invisible; where the rect meets the bubble's oval border against a dark
background it is a halo of melted white outside the bubble. r48 added the
feather for display lettering on gradient art (a hard slab there); the cost
on ordinary bubbles is what he is pointing at now.

Fix, patch edge only: the blurred pass goes, entirely. What remains is the
exact opaque core r48-r77 already drew -- same bounds (full rect inset by
half the old feather), same corner radius (0.18 of the short side), same
sampled fill -- drawn once, crisp, with no mask filter. So nothing opaque
gets bigger, the cover over the original lettering is the same opaque cover
as before (the feather zone was translucent and never hid a glyph), and no
pixel of fill is painted outside that rounded rect.

Deliberately untouched: grouping (r72/r77), the legible floor, box growth,
font size, the r76 bold levels, selection, and the r76 text halo. The halo
is not this glow: it is a zero-offset shadow of at most 10% of the text size
in the patch colour, the text sits a full pad inside its box and the patch
extends past the box, so it lands on the flat patch and is invisible there.
Removing it would undo what he asked for in r76 for no visible gain here.

Honest limit: there is no bubble-outline detection in the active chain (the
r66 enclosure code is not invoked -- Ahmed rejected its bigger bubbles), so
the patch is still a rounded rect, not the bubble's own oval. If a grown
box's rect corner already sat outside a tight oval, that corner is now a
clean crisp edge in the sampled colour instead of a blurred glow, but it is
not clipped to the border. Clipping to the real outline is a bigger change
than this version.

RENDER_VERSION 10 -> 11 so loose cached pages redraw with the crisp edge
instead of showing the old glow. Archived CBZ chapters keep their stored
pictures until deleted and re-translated, as always.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
RENDERER = MT + 'TranslateRenderer.kt'
CACHE = MT + 'TranslateCache.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r78: ' + message)
    sys.exit(1)


def read(path):
    return (root / path).read_text(encoding='utf-8')


def write(path, text):
    (root / path).write_text(text, encoding='utf-8')


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    write(path, text.replace(old, new))


# --- the patch: one crisp rounded rect, no blurred pass --------------------
rep(RENDERER,
    'import android.graphics.BlurMaskFilter\n',
    '')

rep(RENDERER,
    """        // Every patch first: a patch can then never cover a translation drawn before it.
        // The patch reaches past the text rect and its edge is feathered: a tight
        // rounded rect left the original white lettering showing at the corners
        // and a hard black slab against gradient art (Ahmed's MADNESS page).
        if (fillBackground) {
            for (item in placed) {
                val reach = item.pad * 1.5f
                val patchLeft = max(0f, item.left - reach)
                val patchTop = max(0f, item.top - reach)
                val patchRight = min(output.width.toFloat(), item.right + reach)
                val patchBottom = min(output.height.toFloat(), item.bottom + reach)
                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                val feather = max(4f, item.pad * 0.9f)
                background.color = item.fillColor
                background.maskFilter = BlurMaskFilter(feather, BlurMaskFilter.Blur.NORMAL)
                canvas.drawRoundRect(patchLeft, patchTop, patchRight, patchBottom, radius, radius, background)
                background.maskFilter = null
                val inset = feather * 0.5f
                canvas.drawRoundRect(
                    patchLeft + inset, patchTop + inset,
                    patchRight - inset, patchBottom - inset,
                    radius, radius, background,
                )
            }
        }""",
    """        // Every patch first: a patch can then never cover a translation drawn before it.
        // One crisp rounded rect, and nothing else. r48 drew this patch twice: a
        // blurred pass (BlurMaskFilter, radius 0.9 * pad) under an opaque core, to
        // soften display lettering on gradient art. NORMAL blur spreads the fill
        // well past the rect's own edge, so on an ordinary bubble against a dark
        // background the white melted out past the oval border as a glow -- the
        // shape Ahmed circled in r77. The blurred pass is gone; what is drawn is
        // exactly the opaque core that was always there (the full rect inset by
        // half the old feather, same radius, same sampled fill), so the cover over
        // the original lettering does not shrink and no fill lands outside the rect.
        if (fillBackground) {
            for (item in placed) {
                val reach = item.pad * 1.5f
                val patchLeft = max(0f, item.left - reach)
                val patchTop = max(0f, item.top - reach)
                val patchRight = min(output.width.toFloat(), item.right + reach)
                val patchBottom = min(output.height.toFloat(), item.bottom + reach)
                val radius = min(patchRight - patchLeft, patchBottom - patchTop) * 0.18f
                val inset = max(4f, item.pad * 0.9f) * 0.5f
                background.color = item.fillColor
                background.maskFilter = null
                canvas.drawRoundRect(
                    patchLeft + inset, patchTop + inset,
                    patchRight - inset, patchBottom - inset,
                    radius, radius, background,
                )
            }
        }""")

# --- loose cached pages redraw without the glow ----------------------------
rep(CACHE, '        const val RENDER_VERSION = 10\n',
    '        const val RENDER_VERSION = 11\n')

# --- version ---------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1366') != 1:
    die('expected versionCode 1366 from r77')
write(GRADLE, gradle.replace('\t\tversionCode = 1366', '\t\tversionCode = 1367'))

# --- post-conditions --------------------------------------------------------
renderer = read(RENDERER)
if 'BlurMaskFilter(' in renderer or 'import android.graphics.BlurMaskFilter' in renderer:
    die('the blurred patch pass survived')
if renderer.count('canvas.drawRoundRect(') != 1:
    die('expected exactly one patch draw')
for token in ('background.maskFilter = null',
              'val inset = max(4f, item.pad * 0.9f) * 0.5f',
              '* 0.18f',
              # r76 must survive untouched: bold levels and the text halo
              'applyBoldLevel(boldLevel, candidates[index])',
              'setShadowLayer(max(1.5f, size * 0.10f)'):
    if token not in renderer:
        die('renderer missing ' + token)
if 'RENDER_VERSION = 11' not in read(CACHE):
    die('render version not bumped')
if read(GRADLE).count('versionCode = 1367') != 1:
    die('version not bumped')

print('r78: no blurred patch pass, one crisp rounded rect, render version 11')
