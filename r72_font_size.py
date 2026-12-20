#!/usr/bin/env python3
"""KoTo Lite r72 (part two): the translation font size becomes a 1-100 control.

Ahmed, 2026-12-20: "ينفع نزود اوبشن اقدر فيه اتحكم في حجم خط الترجمه من 1 الي 100 لان
الوبشن الحالي مع خط انا بستخدمه طالع صغير".

What the old control was: three choices, صغير / عادي / كبير, stored as a string under
`translate_size` and mapped to scale 0.85 / 1.0 / 1.15. That scale only multiplies the
starting size the renderer tries inside the OCR box, and the "comfortable" target that
stops the box growing was clamped by min(scale, 1f) -- so 1.15 could not actually reach
past 1.0, which is why his wider font came out small.

Now: one integer, 1 to 100, under `translate_size_value`.
- sizeScale() = 0.30 + (value - 1) * (2.20 / 99): 1 -> 0.30, 40 -> 1.17, 100 -> 2.50.
  The default is 40, a touch above the old maximum, so the shipped look is preserved.
- The old three-way setting is migrated on first read (صغير 30, عادي 40, كبير 55), so an
  existing install keeps its choice.
- The renderer's comfortable target is no longer clamped: a high value keeps growing the
  box through the growth stages until the text really is that big.
- The legible floor is not fought: nothing is drawn below 10.5px (r72's floor). A value
  low enough to want smaller text still renders at the floor, the settings screen says so,
  and the page trail's min= shows the size actually drawn.
- renderStyle() now carries the number, so moving the slider re-renders cached pages
  instead of serving the old size.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettings.kt'
RUNNER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRunner.kt'
RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r72font: ' + message)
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


# --- settings ---------------------------------------------------------------
rep(SETTINGS,
    '    private const val KEY_SIZE = "translate_size"\n',
    '    private const val KEY_SIZE = "translate_size"\n'
    '    private const val KEY_SIZE_VALUE = "translate_size_value"\n'
    '\n'
    '    /** The slider the user sets: 1 (smallest) to 100 (largest). */\n'
    '    const val SIZE_VALUE_MIN = 1\n'
    '    const val SIZE_VALUE_MAX = 100\n'
    '    const val SIZE_VALUE_DEFAULT = 40\n')

rep(SETTINGS,
    '    fun setSize(context: Context, size: Size) {\n'
    '        init(context).edit().putString(KEY_SIZE, size.name).apply()\n'
    '    }\n',
    '    fun setSize(context: Context, size: Size) {\n'
    '        init(context).edit().putString(KEY_SIZE, size.name).apply()\n'
    '    }\n'
    '\n'
    '    /**\n'
    '     * The font size the user set, 1 to 100. An install that still holds the old\n'
    '     * three-way choice is migrated on first read, so nobody loses their setting.\n'
    '     */\n'
    '    fun sizeValue(context: Context): Int {\n'
    '        val prefs = init(context)\n'
    '        if (!prefs.contains(KEY_SIZE_VALUE)) {\n'
    '            val migrated = when (size(context)) {\n'
    '                Size.SMALL -> 30\n'
    '                Size.NORMAL -> SIZE_VALUE_DEFAULT\n'
    '                Size.LARGE -> 55\n'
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
    '     * The multiplier the renderer applies: 1 -> 0.30, 40 -> 1.17 (the shipped look),\n'
    '     * 100 -> 2.50. It is a target, not a promise: the renderer still never draws past\n'
    '     * what the bubble can hold, and never below the legible floor.\n'
    '     */\n'
    '    fun sizeScale(context: Context): Float =\n'
    '        0.30f + (sizeValue(context) - 1) * (2.20f / (SIZE_VALUE_MAX - 1))\n')

rep(SETTINGS,
    '        return "${chosen.name}:${size(context).name}:$fontRevision"',
    '        return "${chosen.name}:${sizeValue(context)}:$fontRevision"')

# --- renderer: a high value must be able to grow -----------------------------
rep(RENDERER,
    '        val comfortable = MIN_TEXT_SIZE * 1.45f * min(scale, 1f)',
    '        // r72: no min(scale, 1f) clamp. The old clamp is why the largest of the\n'
    '        // three old choices could not reach past the normal one, and why a wider\n'
    '        // font came out small. A high slider value keeps growing the box now.\n'
    '        val comfortable = MIN_TEXT_SIZE * 1.45f * scale')

# --- every render site uses the new scale -----------------------------------
rep(RUNNER, 'TranslateSettings.size(context).scale', 'TranslateSettings.sizeScale(context)', count=3)

# --- the settings screen: one slider, 1 to 100 ------------------------------
rep(ACTIVITY,
    '    var sizeChoice by remember { mutableStateOf(TranslateSettings.size(activity)) }',
    '    var sizeValue by remember { mutableStateOf(TranslateSettings.sizeValue(activity)) }')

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
                    androidx.compose.foundation.layout.Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 8.dp),
                    ) {
                        Text(
                            "حجم الترجمة: $sizeValue",
                            style = MaterialTheme.typography.titleMedium,
                        )
                        Text(
                            "من 1 إلى 100. كل ما الرقم يكبر، الخط يترسم أكبر جوه البالونة. " +
                                "الحد الأدنى المقروء مطبّق دايمًا، فالأرقام الصغيرة جدًا بتترسم " +
                                "بأصغر حجم مقروء بدل ما تبقى غير واضحة.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        androidx.compose.material3.Slider(
                            value = sizeValue.toFloat(),
                            onValueChange = { raw ->
                                val next = (raw + 0.5f).toInt()
                                    .coerceIn(TranslateSettings.SIZE_VALUE_MIN, TranslateSettings.SIZE_VALUE_MAX)
                                if (next != sizeValue) {
                                    sizeValue = next
                                    TranslateSettings.setSizeValue(activity, next)
                                }
                            },
                            valueRange = TranslateSettings.SIZE_VALUE_MIN.toFloat()..TranslateSettings.SIZE_VALUE_MAX.toFloat(),
                            steps = TranslateSettings.SIZE_VALUE_MAX - TranslateSettings.SIZE_VALUE_MIN - 1,
                        )
                    }
                }''')

rep(ACTIVITY,
    '                    FontPreview(activity, hasUserFont, userFontRevision, sizeChoice)',
    '                    FontPreview(activity, hasUserFont, userFontRevision, TranslateSettings.sizeScale(activity))')

rep(ACTIVITY,
    '    sizeChoice: TranslateSettings.Size,',
    '    sizeScale: Float,')

rep(ACTIVITY,
    '                    fontSize = (18f * sizeChoice.scale).sp,',
    '                    fontSize = (18f * sizeScale).sp,')

# --- version ---------------------------------------------------------------
gradle = read(GRADLE)
if gradle.count('\t\tversionCode = 1359') != 1:
    die('expected versionCode 1359 from r72')
write(GRADLE, gradle.replace('\t\tversionCode = 1359', '\t\tversionCode = 1360'))

# --- post-conditions -------------------------------------------------------
if 'sizeChoice' in read(ACTIVITY):
    die('settings screen still references the old size choice')
if 'TranslateSettings.size(context).scale' in read(RUNNER):
    die('a render site still uses the old scale')
if 'sizeValue(context)' not in read(SETTINGS):
    die('sizeValue not present')

print('r72font: 1-100 size slider, scale 0.30-2.50, migration from the old three choices')
