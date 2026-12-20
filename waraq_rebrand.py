#!/usr/bin/env python3
"""Final identity pass: KoTo Lite on the Kototoro 2.6.12 base.

Ahmed's notes (2026-12-16): the new build is KoTo Lite again and must install
over the KoTo Lite already on his phone, so it keeps the old package
(org.skepsun.kototoro + .lite suffix = org.skepsun.kototoro.lite) and the same
signing config; versionName matches Kototoro (2.6.12) and versionCode climbs
past r57's 1343 so Android treats it as an upgrade. Icon keeps the familiar
Kototoro/KoTo silhouette, burgundy instead of green. Settings root gains a
Translation entry (Kototoro shape) and the translation page itself is the
grouped-card layout from TranslateSettingsActivity.kt.new.
"""
import pathlib, re
root = pathlib.Path.cwd()

def edit(rel, fn):
    p = root / rel
    s = p.read_text(encoding='utf-8')
    s2 = fn(s)
    assert s2 != s, f'no change in {rel}'
    p.write_text(s2, encoding='utf-8')
    print('kotolite:', rel)

# --- identity: same package as the installed KoTo Lite, upgrade versionCode
def gradle(s):
    assert "applicationId 'org.skepsun.kototoro'" in s, 'base applicationId changed'
    assert "applicationIdSuffix = '.lite'" in s, 'benchmark .lite suffix missing'
    assert any(f"versionName = '{v}'" in s for v in ('2.6.12', '2.7.4')), 'versionName is not a known Kototoro base'
    s2, n = re.subn(r"versionCode = \d+", "versionCode = 1357", s, count=1)
    assert n == 1 and "versionCode = 1357" in s2
    return s2
edit('app/build.gradle', gradle)

# --- app name stays KoTo Lite (assert, do not rename)
strings = (root / 'app/src/main/res/values/strings.xml').read_text(encoding='utf-8')
assert '>KoTo Lite<' in strings, 'app_name is not KoTo Lite'
print('kotolite: app_name KoTo Lite kept')

# --- icon: same familiar silhouette, burgundy instead of blue/green
edit('app/src/main/res/drawable/koto_ic_foreground.xml',
     lambda s: s.replace('#0059C9', '#800020'))
for rel in ['app/src/main/res/values/ic_launcher_background.xml',
            'app/src/main/res/values-night/ic_launcher_background.xml']:
    p = root / rel
    if p.exists():
        edit(rel, lambda s: s.replace('#D9E2FF', '#F3DDE3'))

# --- settings root: Translation entry under Reading & interface (Kototoro shape)
def sections(s):
    anchor = '            // “播放”入口随视频播放器一并移除：本构建只保留漫画。'
    assert anchor in s
    item = '''            settingsRootItem(
                key = "translation",
                iconRes = R.drawable.ic_translate,
                iosIconColor = SettingsRootIconColor.PURPLE,
                title = "Translation",
                summary = "Translation mode, OCR mode, render style",
                onClick = {
                    context.startActivity(
                        android.content.Intent(
                            context,
                            org.skepsun.kototoro.reader.mangatranslate.TranslateSettingsActivity::class.java,
                        ),
                    )
                },
            ),
'''
    return s.replace(anchor, item + anchor, 1)
edit('app/src/main/kotlin/org/skepsun/kototoro/settings/compose/SettingsRootSections.kt', sections)

# --- translation page: grouped-card Kototoro layout, all options kept
new_page = (root / 'lite/TranslateSettingsActivity.kt.new').read_text(encoding='utf-8')
assert 'SettingsPreferenceGroup(title = "General")' in new_page
target = root / 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
assert target.exists()
target.write_text(new_page, encoding='utf-8')
print('kotolite: translation page card layout installed')
print('kotolite identity done: KoTo Lite 2.6.12 (1357), burgundy icon')
