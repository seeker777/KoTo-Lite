#!/usr/bin/env python3
"""KoTo Lite r76: a selected chapter wears a dark navy frame instead of a pale fill.

Ahmed, 2026-12-21: "لما بحتار فصل / الفصل الي بختاره بيضهر حواليه لون كحلي غامق او اسود كده
بيحدده" -- he wants the selected chapter outlined in a dark navy, almost black, the way the
reader in his video does it, and nothing else.

What changes:
- The chapter list row: the 50% primaryContainer wash becomes a 2dp frame in near-black navy,
  on the same 8dp corner radius the row already uses.
- The chapter grid card: the primaryContainer fill, the 4dp primary border and the 30% wash
  over the thumbnail all go; what is left is a 3dp frame in the same navy, so the thumbnail
  stays readable and the selection reads as an outline rather than a tint.
- Dark theme: a near-black line would disappear into a dark surface, so the frame becomes a
  lighter navy (0xFF8FA9CE) there. Both are the same blue family, chosen against the surface
  luminance, so the selection reads as the same deliberate frame in either theme.

Nothing else changes: no ticked circle, no labels, no select-all behaviour, no bold work.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
CARD = 'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/core/ui/chapters/ChapterItemCard.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r76: ' + message)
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


# --- imports --------------------------------------------------------------
rep(CARD,
    'import androidx.compose.foundation.background\n',
    'import androidx.compose.foundation.background\n'
    'import androidx.compose.foundation.border\n')

rep(CARD,
    'import androidx.compose.ui.draw.clip\n',
    'import androidx.compose.ui.draw.clip\n'
    'import androidx.compose.ui.graphics.Color\n'
    'import androidx.compose.ui.graphics.luminance\n')

# --- the frame colour -----------------------------------------------------
rep(CARD,
    '/** Resolved presentation only; chapter identity, resources and persistence stay in each host. */',
    '''/**
 * The frame around a selected chapter: near-black navy on a light surface, a lighter navy on a
 * dark one, because a near-black line disappears into the dark surface. Both are the same blue
 * family, so the selection reads the same way in either theme.
 */
@Composable
private fun selectionOutline(): Color =
    if (MaterialTheme.colorScheme.surface.luminance() < 0.5f) Color(0xFF8FA9CE) else Color(0xFF0D1B2A)

/** Resolved presentation only; chapter identity, resources and persistence stay in each host. */''')

# --- the list row: a frame, not a wash ------------------------------------
rep(CARD,
    '''            .then(when {
                isSelected -> Modifier.background(
                    MaterialTheme.colorScheme.primaryContainer.copy(alpha = .5f), RoundedCornerShape(8.dp))''',
    '''            .then(when {
                // r76: a deliberate dark navy frame around the row. The pale fill it used to be
                // read as a tint rather than a selection.
                isSelected -> Modifier.border(
                    BorderStroke(2.dp, selectionOutline()), RoundedCornerShape(8.dp))''')

# --- the grid card: frame only --------------------------------------------
rep(CARD,
    '''        colors = CardDefaults.cardColors(containerColor = if (isSelected) MaterialTheme.colorScheme.primaryContainer
            else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = .5f)),
        // A thumbnail covers the container colour, so selection also needs the bookmark cards' thick border.
        border = when {
            isSelected -> BorderStroke(4.dp, MaterialTheme.colorScheme.primary)''',
    '''        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = .5f)),
        // r76: selection is a deliberate dark frame, not a fill, so the artwork underneath stays readable.
        border = when {
            isSelected -> BorderStroke(3.dp, selectionOutline())''')

rep(CARD,
    '''                if (isSelected) {
                    Box(Modifier.matchParentSize().background(MaterialTheme.colorScheme.primary.copy(alpha = .3f)))
                }
''',
    '')

# --- version --------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1360') != 1:
    die('expected versionCode 1360 from the r72 build')
write(GRADLE, gradle.replace('\t\tversionCode = 1360', '\t\tversionCode = 1365'))

# --- post-conditions ------------------------------------------------------
text = read(CARD)
for token in ('selectionOutline()', 'BorderStroke(2.dp, selectionOutline())', 'BorderStroke(3.dp, selectionOutline())',
              'import androidx.compose.foundation.border', 'import androidx.compose.ui.graphics.luminance'):
    if token not in text:
        die('missing ' + token)
if 'primaryContainer.copy(alpha = .5f), RoundedCornerShape(8.dp))' in text:
    die('the list row still paints the old fill')
if 'primary.copy(alpha = .3f)' in text:
    die('the grid thumbnail still gets the old wash')

print('r76: selected chapters wear a dark navy frame (list 2dp, grid 3dp), navy lightened on dark surfaces')
