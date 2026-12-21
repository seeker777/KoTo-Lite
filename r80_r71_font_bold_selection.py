#!/usr/bin/env python3
"""KoTo Lite r80: r71 exactly, plus font size 1-100, a Bold switch, and a navy
chapter-selection frame. Nothing else.

Ahmed, 2026-12-21: "سيب كل حاجه كانت ف r71 زي ما هي لان دي كانت اخر حاجه
الترجمه فيها كانت مظبوطه" -- everything in r71 stays as it was, because that was
the last build where the translation was right. So the chain in manga_build.sh is
r71's chain verbatim (r72-r79 are not invoked at all): the grouping, the OCR, the
renderer, the legible floor, and r71's own blurred patch halo are all r71's code,
untouched. This script is the only thing added on top, and it adds only:

1. Translation font size, 1 to 100, on Kototoro's own SettingsSliderPreference
   card (icon, title, summary, value badge, slider -- signature verified against
   the v2.7.4 base this build checks out). The mapping is centred on r71:
   scale = 0.5 + value / 100, so 50 = 1.0 exactly (r71's size), 35 = 0.85 (r71's
   صغير), 65 = 1.15 (r71's كبير), 1 = 0.51, 100 = 1.50. A new storage key
   (translate_size_value_r80) so a value saved by r72-r79 under the old 0.30-2.50
   mapping is never misread; the only migration is from r71's three choices, at
   exactly their old scales. r71's containment cap, min(scale, 1f) on the box's
   comfortable target, is KEPT -- that cap is what kept the text inside the bubble,
   and removing it in r72 is what broke containment. Honest limit, stated on the
   settings screen too: above 50 the font grows only as far as the bubble allows;
   the box does not grow into or past the bubble.

2. Bold, on/off only (no levels, no text halo): a SettingsSwitchPreference right
   under the slider, off by default under a fresh key (translate_bold_r80) so a
   first r80 install draws exactly r71. isFakeBoldText on the renderer's paint,
   the platform's synthetic bold, so it works with any font and measurement and
   drawing share the paint. renderStyle() carries the size and the flag, so cached
   pages re-render when either changes. The font preview follows both.

3. The selected chapter wears a navy (كحلي) frame, as in his screenshot: a 2dp
   dark-navy border on the list row, 3dp on the grid card, no fill and no wash, a
   lighter navy on a dark surface so the line does not disappear. This is r76's
   selection code alone; nothing else from r76 (bold levels, halo) is here.

Cache tags only, so the revert actually reaches his phone: RENDER_VERSION 10 -> 13
and TRANSLATION_VERSION 10 -> 11. Without that, loose pages stored by r72-r79
would be redrawn from their r72/r77 blocks or served as drawn; with it they go
through r71's pipeline again once. Archived CBZ chapters are exempt as always and
keep their stored pages until deleted and re-translated.

versionCode 1369 (above r79's 1368, so it installs over it), versionName stays
2.7.4. Built with publish=false: artifact only, no release.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
MT = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/'
SETTINGS = MT + 'TranslateSettings.kt'
RUNNER = MT + 'TranslateRunner.kt'
RENDERER = MT + 'TranslateRenderer.kt'
ACTIVITY = MT + 'TranslateSettingsActivity.kt'
CACHE = MT + 'TranslateCache.kt'
CARD = 'core-ui/src/commonMain/kotlin/org/skepsun/kototoro/core/ui/chapters/ChapterItemCard.kt'
DRAWABLE = 'app/src/main/res/drawable/ic_format_bold.xml'
GRADLE = 'app/build.gradle'


def die(message):
    print('r80: ' + message)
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


# --- guard: this really is the r71 tree, halo and all ------------------------
renderer = read(RENDERER)
for token in ('BlurMaskFilter(',                       # r71's blurred patch halo, kept
              'val comfortable = MIN_TEXT_SIZE * 1.45f * min(scale, 1f)',
              'private const val HARD_MIN_TEXT_SIZE = 7f'):
    if token not in renderer:
        die('not the r71 renderer, missing ' + token)
for token in ('isFakeBoldText', 'selectionOutline', 'setShadowLayer', 'boldLevel',
              'bubbleShape', 'HARD_MIN_TEXT_SIZE = 10.5f'):
    if token in renderer:
        die('a post-r71 change is in the renderer: ' + token)
if 'translate_size_value' in read(SETTINGS):
    die('a post-r71 size setting is already present')

# --- 1. the size setting: 1-100, 50 is r71 exactly --------------------------
rep(SETTINGS,
    '    private const val KEY_SIZE = "translate_size"\n',
    '    private const val KEY_SIZE = "translate_size"\n'
    '    // r80: a fresh key. r72-r79 stored 1-100 under translate_size_value with a\n'
    '    // different mapping (0.30-2.50), so that value must never be read here.\n'
    '    private const val KEY_SIZE_VALUE = "translate_size_value_r80"\n'
    '    private const val KEY_BOLD = "translate_bold_r80"\n'
    '\n'
    '    /** The slider the user sets: 1 (smallest) to 100 (largest), 50 = the original size. */\n'
    '    const val SIZE_VALUE_MIN = 1\n'
    '    const val SIZE_VALUE_MAX = 100\n'
    '    const val SIZE_VALUE_DEFAULT = 50\n')

rep(SETTINGS,
    '    fun setSize(context: Context, size: Size) {\n'
    '        init(context).edit().putString(KEY_SIZE, size.name).apply()\n'
    '    }\n',
    '    fun setSize(context: Context, size: Size) {\n'
    '        init(context).edit().putString(KEY_SIZE, size.name).apply()\n'
    '    }\n'
    '\n'
    '    /**\n'
    '     * The font size the user set, 1 to 100. The only migration is from r71\'s three\n'
    '     * choices, at exactly their old scales (صغير 35 = 0.85, عادي 50 = 1.0,\n'
    '     * كبير 65 = 1.15), so an r71 install keeps the size it had.\n'
    '     */\n'
    '    fun sizeValue(context: Context): Int {\n'
    '        val prefs = init(context)\n'
    '        if (!prefs.contains(KEY_SIZE_VALUE)) {\n'
    '            val migrated = when (size(context)) {\n'
    '                Size.SMALL -> 35\n'
    '                Size.NORMAL -> SIZE_VALUE_DEFAULT\n'
    '                Size.LARGE -> 65\n'
    '            }\n'
    '            prefs.edit().putInt(KEY_SIZE_VALUE, migrated).apply()\n'
    '            return migrated\n'
    '        }\n'
    '        return prefs.getInt(KEY_SIZE_VALUE, SIZE_VALUE_DEFAULT)\n'
    '            .coerceIn(SIZE_VALUE_MIN, SIZE_VALUE_MAX)\n'
    '    }\n'
    '\n'
    '    fun setSizeValue(context: Context, value: Int) {\n'
    '        init(context).edit()\n'
    '            .putInt(KEY_SIZE_VALUE, value.coerceIn(SIZE_VALUE_MIN, SIZE_VALUE_MAX))\n'
    '            .apply()\n'
    '    }\n'
    '\n'
    '    /**\n'
    '     * The multiplier the renderer applies: 50 -> 1.0 (r71 exactly), 1 -> 0.51,\n'
    '     * 100 -> 1.50. It is a target, not a promise: r71\'s containment cap stays in\n'
    '     * the renderer, so above 50 the text grows only as far as the bubble allows\n'
    '     * and the box never grows past it.\n'
    '     */\n'
    '    fun sizeScaleFor(value: Int): Float =\n'
    '        0.5f + value.coerceIn(SIZE_VALUE_MIN, SIZE_VALUE_MAX) / 100f\n'
    '\n'
    '    fun sizeScale(context: Context): Float = sizeScaleFor(sizeValue(context))\n'
    '\n'
    '    /**\n'
    '     * Bold translated text, on or off. The renderer asks the platform for synthetic\n'
    '     * bold, so this works with every font: the bundled ones, the system font and a\n'
    '     * font he imported all have no real bold face. Off by default, so a first r80\n'
    '     * install draws exactly r71.\n'
    '     */\n'
    '    fun isBold(context: Context): Boolean = init(context).getBoolean(KEY_BOLD, false)\n'
    '\n'
    '    fun setBold(context: Context, bold: Boolean) {\n'
    '        init(context).edit().putBoolean(KEY_BOLD, bold).apply()\n'
    '    }\n')

rep(SETTINGS,
    '        return "${chosen.name}:${size(context).name}:$fontRevision"',
    '        // r80: the size number and the bold flag are part of the style, so changing\n'
    '        // either re-renders cached pages instead of serving the old drawing.\n'
    '        val boldMark = if (isBold(context)) "b" else "n"\n'
    '        return "${chosen.name}:r80-${sizeValue(context)}:$boldMark:$fontRevision"')

# --- 2. bold in the renderer; nothing else in it moves -----------------------
rep(RENDERER,
    '''        typeface: Typeface = Typeface.create("sans-serif", Typeface.NORMAL),
        scale: Float = 1f,
    ): Pair<Bitmap, Report> {''',
    '''        typeface: Typeface = Typeface.create("sans-serif", Typeface.NORMAL),
        scale: Float = 1f,
        bold: Boolean = false,
    ): Pair<Bitmap, Report> {''')

rep(RENDERER,
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor,
                groups.filter { it !== group }.map { it.rect },''',
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor, bold,
                groups.filter { it !== group }.map { it.rect },''')

rep(RENDERER,
    '''        typeface: Typeface,
        scale: Float,
        fillColor: Int,
        neighbours: List<RectF>,''',
    '''        typeface: Typeface,
        scale: Float,
        fillColor: Int,
        bold: Boolean,
        neighbours: List<RectF>,''')

rep(RENDERER,
    '''            this.typeface = typeface
            isSubpixelText = true
        }''',
    '''            this.typeface = typeface
            isSubpixelText = true
            // r80: synthetic bold, on or off. The platform thickens whatever face is in
            // use, so a font without a bold face (his, and all the bundled ones) still
            // draws bold, and measurement and drawing share this paint. Off, this is
            // r71's paint exactly.
            isFakeBoldText = bold
        }''')

# --- every render site: the new scale and the bold flag ----------------------
rep(RUNNER, 'TranslateSettings.size(context).scale', 'TranslateSettings.sizeScale(context)', count=3)

rep(RUNNER,
    '''                TranslateSettings.typeface(context),
                TranslateSettings.sizeScale(context),
            ).first''',
    '''                TranslateSettings.typeface(context),
                TranslateSettings.sizeScale(context),
                TranslateSettings.isBold(context),
            ).first''')

rep(RUNNER,
    '                source, hit.first, overlay, TranslateSettings.typeface(context), TranslateSettings.sizeScale(context),',
    '                source, hit.first, overlay, TranslateSettings.typeface(context), TranslateSettings.sizeScale(context),\n'
    '                TranslateSettings.isBold(context),')

rep(RUNNER,
    '''            TranslateSettings.typeface(context),
            TranslateSettings.sizeScale(context),
        )''',
    '''            TranslateSettings.typeface(context),
            TranslateSettings.sizeScale(context),
            TranslateSettings.isBold(context),
        )''')

# --- the settings screen: Kototoro's own slider card, then the Bold switch ---
rep(ACTIVITY,
    'import org.skepsun.kototoro.settings.compose.SettingsSectionScaffold\n',
    'import org.skepsun.kototoro.settings.compose.SettingsSectionScaffold\n'
    'import org.skepsun.kototoro.settings.compose.SettingsSliderPreference\n')

rep(ACTIVITY,
    '    var sizeChoice by remember { mutableStateOf(TranslateSettings.size(activity)) }',
    '    var sizeValue by remember { mutableStateOf(TranslateSettings.sizeValue(activity)) }\n'
    '    var boldText by remember { mutableStateOf(TranslateSettings.isBold(activity)) }')

rep(ACTIVITY,
    '''                item {
                    SettingsChoicePreference(
                        title = "حجم الترجمة",
                        value = sizeChoice,
                        options = listOf(
                            SettingsChoiceOption(TranslateSettings.Size.SMALL, "صغير"),
                            SettingsChoiceOption(TranslateSettings.Size.NORMAL, "عادي"),
                            SettingsChoiceOption(TranslateSettings.Size.LARGE, "كبير"),
                        ),
                        iconRes = R.drawable.ic_aspect_ratio,
                    ) { value ->
                        sizeChoice = value
                        TranslateSettings.setSize(activity, value)
                    }
                }''',
    '''                item {
                    // r80: Kototoro's own slider card -- icon, title, summary, the number
                    // in a badge, and the slider -- like the rest of the settings.
                    SettingsSliderPreference(
                        title = "حجم الترجمة",
                        summary = "50 هو الحجم الأصلي، وفوقه الخط يكبر على قد ما البلونة تستحمل.",
                        iconRes = R.drawable.ic_aspect_ratio,
                        value = sizeValue,
                        valueRange = TranslateSettings.SIZE_VALUE_MIN..TranslateSettings.SIZE_VALUE_MAX,
                        step = 1,
                        valueText = { it.toString() },
                        onValueChange = { value ->
                            sizeValue = value
                            TranslateSettings.setSizeValue(activity, value)
                        },
                    )
                }
                item {
                    SettingsSwitchPreference(
                        title = "خط عريض",
                        summary = "الترجمة بخط عريض، مع أي خط تختاره.",
                        iconRes = R.drawable.ic_format_bold,
                        checked = boldText,
                    ) { value ->
                        boldText = value
                        TranslateSettings.setBold(activity, value)
                    }
                }''')

rep(ACTIVITY,
    '                    FontPreview(activity, hasUserFont, userFontRevision, sizeChoice)',
    '                    FontPreview(activity, hasUserFont, userFontRevision, TranslateSettings.sizeScaleFor(sizeValue), boldText)')

rep(ACTIVITY,
    '    sizeChoice: TranslateSettings.Size,',
    '    sizeScale: Float,\n'
    '    bold: Boolean,')

rep(ACTIVITY,
    '                    fontSize = (18f * sizeChoice.scale).sp,',
    '                    fontSize = (18f * sizeScale).sp,\n'
    '                    fontWeight = if (bold) androidx.compose.ui.text.font.FontWeight.Bold\n'
    '                    else androidx.compose.ui.text.font.FontWeight.Normal,')

write(DRAWABLE,
      '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
      '    android:width="24dp"\n'
      '    android:height="24dp"\n'
      '    android:viewportWidth="24"\n'
      '    android:viewportHeight="24"\n'
      '    android:tint="?attr/colorControlNormal">\n'
      '    <path\n'
      '        android:fillColor="@android:color/white"\n'
      '        android:pathData="M15.6,10.26c0.84,-0.83 1.5,-1.99 1.5,-3.26 0,-2.73 -2.27,-5 -5,-5H7v14h6.04c2.51,0 4.46,-2.06 4.46,-4.57 0,-1.39 -0.7,-2.68 -1.9,-3.17zM10,4h2.5c0.83,0 1.5,0.67 1.5,1.5S13.33,7 12.5,7H10V4zM13.5,14H10v-3h3.5c0.83,0 1.5,0.67 1.5,1.5s-0.67,1.5 -1.5,1.5z" />\n'
      '</vector>\n')

# --- 3. the navy frame on the selected chapter (r76's selection code alone) --
rep(CARD,
    'import androidx.compose.foundation.background\n',
    'import androidx.compose.foundation.background\n'
    'import androidx.compose.foundation.border\n')

rep(CARD,
    'import androidx.compose.ui.draw.clip\n',
    'import androidx.compose.ui.draw.clip\n'
    'import androidx.compose.ui.graphics.Color\n'
    'import androidx.compose.ui.graphics.luminance\n')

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

rep(CARD,
    '''            .then(when {
                isSelected -> Modifier.background(
                    MaterialTheme.colorScheme.primaryContainer.copy(alpha = .5f), RoundedCornerShape(8.dp))''',
    '''            .then(when {
                // r80: a deliberate dark navy frame around the row, no fill. The pale fill it
                // used to be read as a tint rather than a selection.
                isSelected -> Modifier.border(
                    BorderStroke(2.dp, selectionOutline()), RoundedCornerShape(8.dp))''')

rep(CARD,
    '''        colors = CardDefaults.cardColors(containerColor = if (isSelected) MaterialTheme.colorScheme.primaryContainer
            else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = .5f)),
        // A thumbnail covers the container colour, so selection also needs the bookmark cards' thick border.
        border = when {
            isSelected -> BorderStroke(4.dp, MaterialTheme.colorScheme.primary)''',
    '''        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = .5f)),
        // r80: selection is a deliberate dark frame, not a fill, so the artwork underneath stays readable.
        border = when {
            isSelected -> BorderStroke(3.dp, selectionOutline())''')

rep(CARD,
    '''                if (isSelected) {
                    Box(Modifier.matchParentSize().background(MaterialTheme.colorScheme.primary.copy(alpha = .3f)))
                }
''',
    '')

# --- cache tags: loose r72-r79 pages go through r71's pipeline again ---------
rep(CACHE, '        const val RENDER_VERSION = 10\n',
    '        // r80: 13, past r79\'s 12, so a loose page drawn by r72-r79 is drawn\n'
    '        // again by r71\'s renderer instead of being served as it was.\n'
    '        const val RENDER_VERSION = 13\n')

rep(CACHE, '        const val TRANSLATION_VERSION = 10',
    '        // r80: 11, so loose and pinned pages retranslate once through r71\'s\n'
    '        // grouping rather than keeping r72/r77 blocks. An archived CBZ chapter\n'
    '        // keeps its pages until it is deleted or translated again.\n'
    '        const val TRANSLATION_VERSION = 11')

# --- version: above r79, so it installs over it ------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1358') != 1:
    die('expected versionCode 1358 from r71')
write(GRADLE, gradle.replace('\t\tversionCode = 1358', '\t\tversionCode = 1369'))

# --- post-conditions ----------------------------------------------------------
renderer = read(RENDERER)
for token in ('BlurMaskFilter(',                                   # r71's halo, still there
              'val comfortable = MIN_TEXT_SIZE * 1.45f * min(scale, 1f)',
              'private const val HARD_MIN_TEXT_SIZE = 7f',
              'isFakeBoldText = bold', 'bold: Boolean = false,', 'fillColor, bold,'):
    if token not in renderer:
        die('renderer missing ' + token)
for token in ('setShadowLayer', 'boldLevel', 'bubbleShape', 'HARD_MIN_TEXT_SIZE = 10.5f'):
    if token in renderer:
        die('a post-r71 renderer change crept in: ' + token)
settings = read(SETTINGS)
for token in ('translate_size_value_r80', 'translate_bold_r80', 'SIZE_VALUE_DEFAULT = 50',
              '0.5f + value.coerceIn(SIZE_VALUE_MIN, SIZE_VALUE_MAX) / 100f',
              'Size.SMALL -> 35', 'Size.LARGE -> 65', 'r80-${sizeValue(context)}'):
    if token not in settings:
        die('settings missing ' + token)
if read(RUNNER).count('TranslateSettings.isBold(context)') != 3:
    die('a render site is missing the bold flag')
if 'TranslateSettings.size(context).scale' in read(RUNNER):
    die('a render site still uses the old three-choice scale')
activity = read(ACTIVITY)
if 'sizeChoice' in activity:
    die('settings screen still references the old size choice')
for token in ('SettingsSliderPreference(', 'import org.skepsun.kototoro.settings.compose.SettingsSliderPreference',
              'valueText = { it.toString() }', 'خط عريض', '50 هو الحجم الأصلي'):
    if token not in activity:
        die('settings screen missing ' + token)
card = read(CARD)
for token in ('BorderStroke(2.dp, selectionOutline())', 'BorderStroke(3.dp, selectionOutline())',
              'Color(0xFF0D1B2A)', 'Color(0xFF8FA9CE)'):
    if token not in card:
        die('chapter card missing ' + token)
if 'primaryContainer.copy(alpha = .5f), RoundedCornerShape(8.dp))' in card:
    die('the list row still paints the old fill')
if 'primary.copy(alpha = .3f)' in card:
    die('the grid thumbnail still gets the old wash')
cache = read(CACHE)
if 'RENDER_VERSION = 13' not in cache or 'TRANSLATION_VERSION = 11' not in cache:
    die('cache tags not bumped')
if read(GRADLE).count('versionCode = 1369') != 1:
    die('version not bumped')

print('r80: r71 exactly (halo and containment cap kept) + size 1-100 (50 = r71), '
      'Bold switch, navy selection frame, render 13 / translation 11, versionCode 1369')
