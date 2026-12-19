#!/usr/bin/env python3
"""r65 icon, corrected (Ahmed, 2026-12-19): keep the CURRENT icon shape,
recolour it only.

Ahmed corrected the first r65 attempt: he does NOT want the old bear/Totoro
shape back. He wants the current r58 HD glyph exactly as it is -- same
silhouette, same proportions, same belly cut-out, same padding -- in the old
colours: light-blue background #D9E2FF, blue glyph #0059C9.

Why a flat recolour is exact here (checked on the actual r61 pixels, not
assumed):
- drawable-nodpi/koto_icon_fg.png (1024x1024) is a single-colour silhouette:
  109,492 of its 113,787 near-opaque pixels are exactly cream #FAEEDC and the
  rest are +-2 of it or a faint near-white antialias fringe. There is no
  shading, no eyes, no detail to destroy; the belly is a transparent
  cut-out. All edge quality lives in the alpha channel (252 alpha values),
  so we keep alpha byte-for-byte and only set RGB to blue. Shape and
  antialiasing are therefore unchanged by construction.
- The legacy launcher/round PNGs are that same glyph composited on burgundy
  #650D26 behind a rounded/circular mask. Each pixel is projected onto the
  burgundy->cream segment to recover its glyph coverage t (this keeps the
  blended edge pixels blended), then written as light-blue->blue at the same
  t, alpha untouched. Mask, padding and edges stay exactly as shipped.

Surfaces:
- Adaptive: XML unchanged (still @drawable/koto_icon_fg over
  @color/ic_launcher_background); foreground recoloured blue, background
  colour #650D26 -> #D9E2FF in values/ AND values-night/.
- Legacy mipmap ic_launcher / ic_launcher_round x5: recoloured as above.
- Notification koto_ic_stat x5: r58 already made these a pure-white
  silhouette of the CURRENT glyph (verified: every pixel #FFFFFF, alpha
  carries the shape). Android tints small icons, so they are left untouched.
- Shortcut ic_shortcut_default x5: these were still the OLD bear (blue on
  #F2F2F2, generated early in the chain and never updated by r58), so they
  are replaced with the recoloured current round icon at the same density
  (identical pixel sizes: 48/72/96/144/192).
- mipmap ic_launcher_foreground.webp x5 (old blue bear, used by the nightly
  adaptive icon) -> PNG of the recoloured current foreground at the same
  size (108dp canvas, same proportions), webp removed so no duplicate stem.
- Monochrome/themed icon: koto_ic_mono and ic_launcher_monochrome were still
  the old white bear vector (solid, no belly cut-out). Replaced with a white
  PNG of the current glyph (alpha exact), so themed icons match too.
- drawable/koto_ic_foreground.xml: unreferenced old burgundy vector; removed
  only after asserting nothing under app/src references it.
- banner_tv and the manifest/authenticator icons point at ic_launcher(_round)
  and follow automatically. avd_splash is theme-coloured, never burgundy.

Icon only. Run after r58_batch.py in the chain (cwd = repo root, like the
other r-scripts). Pillow is installed earlier in manga_build.sh.
"""
import pathlib
from collections import Counter

from PIL import Image

root = pathlib.Path.cwd()
RES = root / 'app/src/main/res'
assert RES.is_dir(), f'res tree not found under {root}'
DENSITIES = ['mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi']

BLUE = (0x00, 0x59, 0xC9)        # #0059C9, old glyph blue
LIGHT_BLUE = (0xD9, 0xE2, 0xFF)  # #D9E2FF, old background
BURGUNDY = (0x65, 0x0D, 0x26)    # #650D26, current background
CREAM = (0xFA, 0xEE, 0xDC)       # #FAEEDC, current glyph
WHITE = (0xFF, 0xFF, 0xFF)


def read(rel):
    p = RES / rel
    assert p.is_file(), f'missing {rel}'
    return p.read_text(encoding='utf-8')


def solid_with_alpha(im, rgb):
    """Same alpha (shape + antialiasing), one RGB everywhere. RGB under
    transparent pixels is set too, so scaling can never halo."""
    out = Image.new('RGBA', im.size, rgb + (0,))
    out.putalpha(im.getchannel('A'))
    return out


def recolour_composite(im):
    """Burgundy bg + cream glyph -> light-blue bg + blue glyph, keeping each
    pixel's glyph coverage and alpha."""
    d = tuple(c - b for c, b in zip(CREAM, BURGUNDY))
    denom = sum(v * v for v in d)
    px = []
    for r, g, b, a in im.getdata():
        t = ((r - BURGUNDY[0]) * d[0] + (g - BURGUNDY[1]) * d[1]
             + (b - BURGUNDY[2]) * d[2]) / denom
        t = min(1.0, max(0.0, t))
        px.append(tuple(round(lo + (hi - lo) * t)
                        for lo, hi in zip(LIGHT_BLUE, BLUE)) + (a,))
    out = Image.new('RGBA', im.size)
    out.putdata(px)
    return out


def stems(directory, stem):
    return sorted(p.name for p in directory.glob(stem + '.*'))


# ---------- adaptive XML: must already point at the current foreground ----------
for rel in ('mipmap-anydpi-v26/ic_launcher.xml',
            'mipmap-anydpi-v26/ic_launcher_round.xml'):
    s = read(rel)
    assert '@drawable/koto_icon_fg' in s, f'{rel}: not the current r58 foreground'
    assert '@color/ic_launcher_background' in s
    assert '@drawable/koto_ic_mono' in s
print('r65 icon: adaptive XML kept as-is (current foreground)')

# ---------- background colour: burgundy -> old light blue, day and night ----------
for v in ('values', 'values-night'):
    rel = f'{v}/ic_launcher_background.xml'
    s = read(rel)
    assert '#650D26' in s, f'{rel}: expected burgundy background'
    s = s.replace('#650D26', '#D9E2FF')
    assert '#650D26' not in s and '#D9E2FF' in s
    (RES / rel).write_text(s, encoding='utf-8')
    print('r65 icon:', rel, '#D9E2FF')

# ---------- adaptive foreground: current glyph, cream -> blue ----------
fg_path = RES / 'drawable-nodpi/koto_icon_fg.png'
assert fg_path.is_file(), 'missing drawable-nodpi/koto_icon_fg.png'
fg = Image.open(fg_path).convert('RGBA')
opaque = Counter(p[:3] for p in fg.getdata() if p[3] > 200)
top, top_n = opaque.most_common(1)[0]
assert top == CREAM and top_n > 0.9 * sum(opaque.values()), \
    f'foreground is not the single-cream r58 glyph: {opaque.most_common(3)}'
alpha_before = fg.getchannel('A').tobytes()
fg_blue = solid_with_alpha(fg, BLUE)
assert fg_blue.getchannel('A').tobytes() == alpha_before
fg_blue.save(fg_path)
print('r65 icon: koto_icon_fg', fg.size, 'cream -> #0059C9, alpha exact')

# ---------- monochrome/themed: white current glyph, not the old vector ----------
for stem in ('koto_ic_mono', 'ic_launcher_monochrome'):
    for d in RES.glob('drawable*'):
        if d.is_dir():
            for old in d.glob(stem + '.*'):
                old.unlink()
                print('r65 icon: removed', old.relative_to(root))
    solid_with_alpha(fg, WHITE).save(RES / f'drawable-nodpi/{stem}.png')
    assert stems(RES / 'drawable-nodpi', stem) == [stem + '.png']
print('r65 icon: monochrome = white current glyph')

# ---------- unreferenced old burgundy vector ----------
refs = [p for p in (root / 'app/src').rglob('*.xml')
        if '@drawable/koto_ic_foreground' in p.read_text(encoding='utf-8', errors='ignore')]
assert not refs, f'koto_ic_foreground still referenced by {refs}'
old_vector = RES / 'drawable/koto_ic_foreground.xml'
if old_vector.is_file():
    old_vector.unlink()
    print('r65 icon: removed unreferenced koto_ic_foreground.xml')

# ---------- legacy, shortcuts, mipmap foreground, per density ----------
for d in DENSITIES:
    round_icon = None
    for name in ('ic_launcher', 'ic_launcher_round'):
        p = RES / f'mipmap-{d}/{name}.png'
        assert p.is_file(), f'missing {p}'
        im = Image.open(p).convert('RGBA')
        colours = Counter(q[:3] for q in im.getdata() if q[3] > 200)
        assert colours[BURGUNDY] > 0 and colours[CREAM] > 0, \
            f'{p}: not the burgundy/cream r58 icon {colours.most_common(3)}'
        a0 = im.getchannel('A').tobytes()
        out = recolour_composite(im)
        assert out.getchannel('A').tobytes() == a0 and out.size == im.size
        out.save(p)
        assert stems(RES / f'mipmap-{d}', name) == [name + '.png']
        if name == 'ic_launcher_round':
            round_icon = out
    # shortcut fallback: was the old bear; same size as the round icon
    sc = RES / f'drawable-{d}/ic_shortcut_default.png'
    assert sc.is_file(), f'missing {sc}'
    assert Image.open(sc).size == round_icon.size, f'{sc}: size differs from round icon'
    round_icon.save(sc)
    assert stems(RES / f'drawable-{d}', 'ic_shortcut_default') == ['ic_shortcut_default.png']
    # mipmap foreground (nightly adaptive): old bear webp -> current blue PNG
    mip = RES / f'mipmap-{d}'
    old = sorted(mip.glob('ic_launcher_foreground.*'))
    assert len(old) == 1, f'{mip}: ic_launcher_foreground {old}'
    size = Image.open(old[0]).size
    old[0].unlink()
    fg_blue.resize(size, Image.LANCZOS).save(mip / 'ic_launcher_foreground.png')
    assert stems(mip, 'ic_launcher_foreground') == ['ic_launcher_foreground.png']
    # notification: assert it really is the white current silhouette, keep it
    stat = RES / f'drawable-{d}/koto_ic_stat.png'
    assert stat.is_file(), f'missing {stat}'
    assert all(q[:3] == WHITE for q in Image.open(stat).convert('RGBA').getdata()), \
        f'{stat}: notification icon is not pure white'
    print(f'r65 icon: {d} legacy+round+shortcut+foreground recoloured, stat kept')

# ---------- final check: no burgundy/cream left on any icon surface ----------
for rel in ('mipmap-anydpi-v26/ic_launcher.xml', 'mipmap-anydpi-v26/ic_launcher_round.xml',
            'values/ic_launcher_background.xml', 'values-night/ic_launcher_background.xml'):
    s = read(rel)
    for gone in ('#650D26', '#800020', '#F3DDE3'):
        assert gone not in s, f'{gone} still in {rel}'
for p in [fg_path] + [RES / f'mipmap-{d}/{n}.png' for d in DENSITIES
                      for n in ('ic_launcher', 'ic_launcher_round', 'ic_launcher_foreground')] \
        + [RES / f'drawable-{d}/ic_shortcut_default.png' for d in DENSITIES]:
    cols = {q[:3] for q in Image.open(p).convert('RGBA').getdata() if q[3] > 200}
    assert BURGUNDY not in cols and CREAM not in cols, f'old colours still in {p}'
print('r65 icon done: current shape kept, blue #0059C9 glyph on light blue '
      '#D9E2FF, day and night, notifications white as before')
