"""Phase 1: take the tracking surfaces out of the reader's UI.

Settings entry, top-level menu row, the users/tracking screen, and the metadata (Shikimori) tab in
search. The integrations behind them stay in the tree, unreachable.
"""
import os
import re

APP = 'app/src/main/kotlin/org/skepsun/kototoro'
ROOT_SECTIONS = APP + '/settings/compose/SettingsRootSections.kt'
TOP_BAR = APP + '/main/ui/compose/KototoroTopBar.kt'
SETTINGS_ACTIVITY = APP + '/settings/SettingsActivity.kt'
MAIN_ACTIVITY = APP + '/main/ui/MainActivity.kt'
GRADLE = 'app/build.gradle'
DELETE = [
    APP + '/settings/UsersSettingsRoute.kt',
    APP + '/settings/compose/UsersSettingsScreen.kt',
]


def rd(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def wr(p, s):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def balanced(old, new, what):
    """The edit must not change the file's brace or paren balance."""
    for pair in ('{}', '()'):
        a, b = old.count(pair[0]) - old.count(pair[1]), new.count(pair[0]) - new.count(pair[1])
        assert a == b, '%s: %s balance changed (%d -> %d)' % (what, pair, a, b)


def drop_block(text, start_marker):
    """Remove one composable call: found by a line inside it, then widened to the
    enclosing call (the nearest line above that opens a call), and cut through the
    first line at that indentation that closes it."""
    lines = text.split('\n')
    idx = None
    for i, line in enumerate(lines):
        if start_marker in line:
            idx = i
            break
    assert idx is not None, 'marker not found: ' + start_marker
    indent = len(lines[idx]) - len(lines[idx].lstrip())
    opener = None
    for k in range(idx - 1, -1, -1):
        line = lines[k]
        if not line.strip():
            continue
        ind = len(line) - len(line.lstrip())
        if ind < indent and line.rstrip().endswith('('):
            opener = k
            indent = ind
            break
    assert opener is not None, 'no opening call above ' + start_marker
    for j in range(idx + 1, len(lines)):
        line = lines[j]
        if line.strip() and len(line) - len(line.lstrip()) == indent and line.strip() in (')', '),'):
            del lines[opener:j + 1]
            out = '\n'.join(lines)
            balanced(text, out, start_marker)
            return out
    raise AssertionError('no closing line for ' + start_marker)


# 1. settings root entry
s = rd(ROOT_SECTIONS)
out = drop_block(s, 'key = "tracking_accounts"')
wr(ROOT_SECTIONS, out)
print('settings root: tracking entry removed')

# 2. top bar menu row
s = rd(TOP_BAR)
out = drop_block(s, 'R.string.tracking_accounts')
wr(TOP_BAR, out)
print('top bar: tracking row removed')

# 3. settings screen: unreachable and harmless, destination kept so nothing else breaks
s = rd(SETTINGS_ACTIVITY)
start = s.index('            SettingsDestination.UsersSettings -> RenderComposeSection(')
end = s.index('            SettingsDestination.SpacesSettings ->', start)
out = s[:start] + '            SettingsDestination.UsersSettings -> Unit\n' + s[end:]
balanced(s, out, 'settings activity')
imports = [line for line in out.split('\n') if 'settings.UsersSettingsRoute' in line]
for line in imports:
    out = out.replace(line + '\n', '', 1)
wr(SETTINGS_ACTIVITY, out)
print('settings activity: users screen unreachable')

for path in DELETE:
    if os.path.exists(path):
        os.remove(path)
        print('deleted', os.path.basename(path))

# 4. metadata (Shikimori) tab in search: never hand the overlay a metadata service
s = rd(MAIN_ACTIVITY)
old = '                    activeMetadataService = activeMetadataService,'
assert old in s
out = s.replace(old, '                    activeMetadataService = null,', 1)
balanced(s, out, 'main activity')
wr(MAIN_ACTIVITY, out)
print('search: metadata tab disabled')

# 5. versionCode bump so it installs over 2.6.5
s = rd(GRADLE)
m = re.search(r'versionCode = (\d+)', s)
assert m
code = int(m.group(1))
out = s[:m.start()] + 'versionCode = %d' % (code + 1) + s[m.end():]
wr(GRADLE, out)
print('versionCode %d -> %d' % (code, code + 1))
