#!/usr/bin/env python3
"""KoTo Lite r77: one bubble is one group again.

Ahmed on r76: "بعد اخر تعديلات البلونه بقت وحشه مكانتش كده قبل r72". The bubble in his
first screenshot carries two groups: the top line is drawn at a visibly smaller size than
the three under it, and a strip of the original Korean shows between the two patches.

The patch code is untouched between r71 and r72 -- same reach (1.5 * pad), same radius
(0.18 of the short side), same feather, same sampled fill. What r72 changed is which boxes
reach it: the legible floor (7 -> 10.5) and the grouping rules. The 2.6-line cap added in
r72 is the one that splits a bubble: it refuses a merge whenever the group would stand more
than 2.6 lines tall, even when the candidate sits a normal line gap under the group's last
line -- which is exactly a bubble's next line. r71 had no such cap, so that bubble was one
group, one size, one patch.

The cap only ever existed to stop a second bubble stacked close above from being swallowed.
A second bubble is separated by a real gap, so the cap now applies only where the gap is
past a normal line gap. Contiguous lines always join, however tall the bubble is.

Nothing else changes: the patch, the floor, the halo and the bold levels stay as r76.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
BLOCK = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateBlock.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r77: ' + message)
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


rep(BLOCK,
    '                // A bubble is at most 2.6 lines tall: past that this is a second\n'
    '                // bubble stacked close above, not another line of this one.\n'
    '                val line = minOf(last.lineHeight, box.lineHeight)\n'
    '                if (line > 0f && box.bottom - boxOf(candidate.first()).top > line * 2.6f) continue\n'
    '                val gap = box.top - last.bottom\n',
    '                // A second bubble stacked close above is separated by a real gap.\n'
    '                // Only there does the height cap apply: a line that sits a normal\n'
    '                // line gap under the group\'s last line is this bubble\'s next line\n'
    '                // however tall the bubble is. Applying the cap to it split one\n'
    '                // bubble into two groups, so its first line was fitted on its own\n'
    '                // -- a smaller size -- and got its own rectangular patch at the top\n'
    '                // of a round bubble, with the original lettering showing between\n'
    '                // the two patches.\n'
    '                val line = minOf(last.lineHeight, box.lineHeight)\n'
    '                val gap = box.top - last.bottom\n'
    '                if (line > 0f && gap > line * 0.95f &&\n'
    '                    box.bottom - boxOf(candidate.first()).top > line * 2.6f\n'
    '                ) {\n'
    '                    continue\n'
    '                }\n')

# --- version ---------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1365') != 1:
    die('expected versionCode 1365 from r76')
write(GRADLE, gradle.replace('\t\tversionCode = 1365', '\t\tversionCode = 1366'))

# --- post-conditions --------------------------------------------------------
text = read(BLOCK)
if 'gap > line * 0.95f &&' not in text:
    die('grouping cap not gated on the gap')
if 'box.top - last.bottom' not in text:
    die('gap not computed before the cap')
if read(GRADLE).count('versionCode = 1366') != 1:
    die('version not bumped')

print('r77: the 2.6-line cap applies only past a normal line gap')
