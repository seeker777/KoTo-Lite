#!/usr/bin/env python3
"""KoTo Lite r75: a bold switch for the translated text, and nothing else.

Ahmed, 2026-12-21: "تقدر تضيف اوبشن جنب اوبشن الخطوط وحجمها اني اقدر اخلي الخط bold او لا؟"

What it does:
- A switch, خط عريض, right under the حجم الترجمة slider, off by default, stored under
  `translate_bold` the same way the size value lives under `translate_size_value`.
- The renderer sets isFakeBoldText on its paint, which is the platform's synthetic bold:
  it thickens whatever face is in use, so it works with the bundled fonts, the system
  font and a font he imported himself -- none of those carry a real bold face.
- renderStyle() carries the flag next to the size, so toggling it re-renders pages that
  are already cached instead of serving the old ones.
- The font preview follows the switch, so what he sees in settings is what the page gets.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettings.kt'
RUNNER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRunner.kt'
RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
DRAWABLE = 'app/src/main/res/drawable/ic_format_bold.xml'
GRADLE = 'app/build.gradle'


def die(message):
    print('r75bold: ' + message)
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


# --- the setting ----------------------------------------------------------
rep(SETTINGS,
    '    private const val KEY_SIZE_VALUE = "translate_size_value"\n',
    '    private const val KEY_SIZE_VALUE = "translate_size_value"\n'
    '    private const val KEY_BOLD = "translate_bold"\n')

rep(SETTINGS,
    '    fun sizeScale(context: Context): Float =\n'
    '        0.30f + (sizeValue(context) - 1) * (2.20f / (SIZE_VALUE_MAX - 1))\n',
    '    fun sizeScale(context: Context): Float =\n'
    '        0.30f + (sizeValue(context) - 1) * (2.20f / (SIZE_VALUE_MAX - 1))\n'
    '\n'
    '    /**\n'
    '     * Bold translated text. The renderer asks the platform for synthetic bold, so this\n'
    '     * works with every font: the bundled ones, the system font and a font he imported\n'
    '     * all have no real bold face, and a real face is never required for it to show.\n'
    '     */\n'
    '    fun isBold(context: Context): Boolean = init(context).getBoolean(KEY_BOLD, false)\n'
    '\n'
    '    fun setBold(context: Context, bold: Boolean) {\n'
    '        init(context).edit().putBoolean(KEY_BOLD, bold).apply()\n'
    '    }\n')

rep(SETTINGS,
    '        return "${chosen.name}:${sizeValue(context)}:$fontRevision"',
    '        // r74: the bold flag is part of the style, so toggling it re-renders cached pages.\n'
    '        val boldMark = if (isBold(context)) "b" else "n"\n'
    '        return "${chosen.name}:${sizeValue(context)}:$boldMark:$fontRevision"')

# --- the renderer ---------------------------------------------------------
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
            // r75: synthetic bold. The platform thickens whatever face is in use, so a font
            // without a bold face (his, and all the bundled ones) still draws bold, and the
            // measurement and the drawing share this paint.
            isFakeBoldText = bold
        }''')

# --- every render site passes the flag ------------------------------------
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

# --- the settings screen: a switch under the size slider -------------------
rep(ACTIVITY,
    '    var sizeValue by remember { mutableStateOf(TranslateSettings.sizeValue(activity)) }',
    '    var sizeValue by remember { mutableStateOf(TranslateSettings.sizeValue(activity)) }\n'
    '    var boldText by remember { mutableStateOf(TranslateSettings.isBold(activity)) }')

rep(ACTIVITY,
    '''                            steps = TranslateSettings.SIZE_VALUE_MAX - TranslateSettings.SIZE_VALUE_MIN - 1,
                        )
                    }
                }''',
    '''                            steps = TranslateSettings.SIZE_VALUE_MAX - TranslateSettings.SIZE_VALUE_MIN - 1,
                        )
                    }
                }
                item {
                    SettingsSwitchPreference(
                        title = "خط عريض",
                        summary = "الترجمة تتكتب بخط عريض. بيشتغل مع أي خط تختاره، حتى لو الخط ملهوش نسخة عريضة.",
                        iconRes = R.drawable.ic_format_bold,
                        checked = boldText,
                    ) { value ->
                        boldText = value
                        TranslateSettings.setBold(activity, value)
                    }
                }''')

rep(ACTIVITY,
    '                    FontPreview(activity, hasUserFont, userFontRevision, TranslateSettings.sizeScale(activity))',
    '                    FontPreview(activity, hasUserFont, userFontRevision, TranslateSettings.sizeScale(activity), TranslateSettings.isBold(activity))')

rep(ACTIVITY,
    '''    userFontRevision: Int,
    sizeScale: Float,
) {''',
    '''    userFontRevision: Int,
    sizeScale: Float,
    bold: Boolean,
) {''')

rep(ACTIVITY,
    '                    fontSize = (18f * sizeScale).sp,',
    '                    fontSize = (18f * sizeScale).sp,\n'
    '                    fontWeight = if (bold) androidx.compose.ui.text.font.FontWeight.Bold\n'
    '                    else androidx.compose.ui.text.font.FontWeight.Normal,')

# --- version ---------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1360') != 1:
    die('expected versionCode 1360 from the r72 build')
write(GRADLE, gradle.replace('\t\tversionCode = 1360', '\t\tversionCode = 1364'))

# --- the icon -------------------------------------------------------------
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

# --- post-conditions ------------------------------------------------------
renderer = read(RENDERER)
for token in ('isFakeBoldText = bold', 'bold: Boolean = false,', 'fillColor, bold,'):
    if token not in renderer:
        die('renderer missing ' + token)
if 'isBold(context)' not in read(SETTINGS):
    die('settings missing isBold')
if read(RUNNER).count('TranslateSettings.isBold(context)') != 3:
    die('a render site is missing the bold flag')
if 'خط عريض' not in read(ACTIVITY):
    die('the switch is missing from the settings screen')

print('r75bold: bold switch beside the size slider, synthetic bold in the renderer, style key carries it')
