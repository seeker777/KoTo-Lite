#!/usr/bin/env python3
"""KoTo Lite r76: bold becomes three levels, and the glyphs get a halo.

Ahmed, 2026-12-21: the on/off switch becomes a three-way choice -- خفيف, متوسط, قوي -- and
the glyphs get an outline so they stay legible on busy or dark artwork.

What the three levels are, in paint terms:
- خفيف   : no synthetic bold, no stroke. This is exactly r72's text, so the default look does
           not change for anyone who never turned the switch on.
- متوسط  : isFakeBoldText = true. The platform's synthetic bold, which is what the switch's
           "on" gave; an existing switch that is on migrates here.
- قوي    : isFakeBoldText = true plus a stroke of 4.5% of the text size in FILL_AND_STROKE,
           so the glyph body is still painted and only its outline thickens. A thin Arabic
           stroke gets heavier, never eaten.

The halo: a shadow layer with zero offset and the patch colour, radius 10% of the text size
(minimum 1.5px). It is a shadow rather than a stroke on purpose -- a shadow is painted behind
the glyph, so the letter keeps its full weight and a thin stroke cannot be swallowed at the
10.5px floor, while a stroke pass would thicken the letter itself and could close up the
counters of small Arabic. The colour is the sampled patch colour, so the ring separates the
text from the artwork instead of disappearing into it, and it is invisible on the flat patch.

The level lives in its own key, `translate_bold_level` (0, 1, 2). The old boolean
`translate_bold` migrates once: on -> متوسط, off -> خفيف. renderStyle() carries the level, so
changing it re-renders pages that are already cached.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettings.kt'
RUNNER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRunner.kt'
RENDERER = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateRenderer.kt'
ACTIVITY = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'


def die(message):
    print('r76bold: ' + message)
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
    '    private const val KEY_BOLD_LEVEL = "translate_bold_level"\n'
    '    private const val KEY_BOLD_OLD = "translate_bold"\n'
    '\n'
    '    /** خفيف, متوسط, قوي. */\n'
    '    const val BOLD_LIGHT = 0\n'
    '    const val BOLD_MEDIUM = 1\n'
    '    const val BOLD_STRONG = 2\n')

rep(SETTINGS,
    '    fun sizeScale(context: Context): Float =\n'
    '        0.30f + (sizeValue(context) - 1) * (2.20f / (SIZE_VALUE_MAX - 1))\n',
    '    fun sizeScale(context: Context): Float =\n'
    '        0.30f + (sizeValue(context) - 1) * (2.20f / (SIZE_VALUE_MAX - 1))\n'
    '\n'
    '    /**\n'
    '     * How heavy the translated text is: 0 خفيف (no synthetic bold, r72\'s look), 1 متوسط\n'
    '     * (the platform\'s synthetic bold), 2 قوي (synthetic bold plus a thin stroke). An\n'
    '     * install that still has the old on/off switch is migrated once: on -> متوسط, off -> خفيف.\n'
    '     */\n'
    '    fun boldLevel(context: Context): Int {\n'
    '        val prefs = init(context)\n'
    '        if (!prefs.contains(KEY_BOLD_LEVEL)) {\n'
    '            val migrated = if (prefs.getBoolean(KEY_BOLD_OLD, false)) BOLD_MEDIUM else BOLD_LIGHT\n'
    '            prefs.edit().putInt(KEY_BOLD_LEVEL, migrated).apply()\n'
    '            return migrated\n'
    '        }\n'
    '        return prefs.getInt(KEY_BOLD_LEVEL, BOLD_LIGHT).coerceIn(BOLD_LIGHT, BOLD_STRONG)\n'
    '    }\n'
    '\n'
    '    fun setBoldLevel(context: Context, level: Int) {\n'
    '        init(context).edit()\n'
    '            .putInt(KEY_BOLD_LEVEL, level.coerceIn(BOLD_LIGHT, BOLD_STRONG))\n'
    '            .apply()\n'
    '    }\n')

rep(SETTINGS,
    '        return "${chosen.name}:${sizeValue(context)}:$fontRevision"',
    '        // r76: the bold level is part of the style, so changing it re-renders cached pages.\n'
    '        return "${chosen.name}:${sizeValue(context)}:${boldLevel(context)}:$fontRevision"')

# --- the renderer ---------------------------------------------------------
rep(RENDERER,
    '''        typeface: Typeface = Typeface.create("sans-serif", Typeface.NORMAL),
        scale: Float = 1f,
    ): Pair<Bitmap, Report> {''',
    '''        typeface: Typeface = Typeface.create("sans-serif", Typeface.NORMAL),
        scale: Float = 1f,
        boldLevel: Int = 0,
    ): Pair<Bitmap, Report> {''')

rep(RENDERER,
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor,''',
    '''            val item = layoutBlock(
                group.text, group.rect, pad, typeface, scale, fillColor, boldLevel,''')

rep(RENDERER,
    '''        typeface: Typeface,
        scale: Float,
        fillColor: Int,
        neighbours: List<RectF>,''',
    '''        typeface: Typeface,
        scale: Float,
        fillColor: Int,
        boldLevel: Int,
        neighbours: List<RectF>,''')

rep(RENDERER,
    '''        scale: Float,
        fillColor: Int,
        floor: Float,
    ): Placed? {''',
    '''        scale: Float,
        fillColor: Int,
        boldLevel: Int,
        floor: Float,
    ): Placed? {''')

rep(RENDERER,
    '            val fit = fitIn(text, rect, pad, paint, scale, fillColor, MIN_TEXT_SIZE) ?: continue',
    '            val fit = fitIn(text, rect, pad, paint, scale, fillColor, boldLevel, MIN_TEXT_SIZE) ?: continue')

rep(RENDERER,
    '        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, HARD_MIN_TEXT_SIZE)',
    '        return best ?: fitIn(text, largest, pad, paint, scale, fillColor, boldLevel, HARD_MIN_TEXT_SIZE)')

rep(RENDERER,
    '            val paint = TextPaint(basePaint).apply { textSize = candidates[index] }',
    '''            val paint = TextPaint(basePaint).apply {
                textSize = candidates[index]
                // r76: the weight he picked, and the halo that keeps the glyphs readable on art.
                applyBoldLevel(boldLevel, candidates[index])
                applyHalo(fillColor, candidates[index])
            }''')

rep(RENDERER,
    '''    private fun fitIn(
        text: String,''',
    '''    /**
     * r76: the three weights. خفيف leaves the text exactly as r72 drew it, متوسط turns on the
     * platform's synthetic bold, قوي adds a stroke of 4.5% of the text size in FILL_AND_STROKE,
     * so the fill is still painted and only the outline thickens.
     */
    private fun TextPaint.applyBoldLevel(level: Int, size: Float) {
        when (level.coerceIn(0, 2)) {
            0 -> {
                isFakeBoldText = false
                style = Paint.Style.FILL
                strokeWidth = 0f
            }
            1 -> {
                isFakeBoldText = true
                style = Paint.Style.FILL
                strokeWidth = 0f
            }
            else -> {
                isFakeBoldText = true
                style = Paint.Style.FILL_AND_STROKE
                strokeWidth = size * 0.045f
            }
        }
    }

    /**
     * r76: a halo in the patch colour. A zero-offset shadow, not a stroke: it is painted behind
     * the glyph, so the letter keeps its full weight and a thin Arabic stroke is never closed up
     * at the small sizes the floor allows. On the flat patch it is invisible; against artwork it
     * is the ring that keeps the text readable.
     */
    private fun TextPaint.applyHalo(fillColor: Int, size: Float) {
        setShadowLayer(max(1.5f, size * 0.10f), 0f, 0f, fillColor)
    }

    private fun fitIn(
        text: String,''')

# --- every render site passes the level -----------------------------------
rep(RUNNER,
    '''                TranslateSettings.typeface(context),
                TranslateSettings.sizeScale(context),
            ).first''',
    '''                TranslateSettings.typeface(context),
                TranslateSettings.sizeScale(context),
                TranslateSettings.boldLevel(context),
            ).first''')

rep(RUNNER,
    '                source, hit.first, overlay, TranslateSettings.typeface(context), TranslateSettings.sizeScale(context),',
    '                source, hit.first, overlay, TranslateSettings.typeface(context), TranslateSettings.sizeScale(context),\n'
    '                TranslateSettings.boldLevel(context),')

rep(RUNNER,
    '''            TranslateSettings.typeface(context),
            TranslateSettings.sizeScale(context),
        )''',
    '''            TranslateSettings.typeface(context),
            TranslateSettings.sizeScale(context),
            TranslateSettings.boldLevel(context),
        )''')

# --- the settings screen: three levels beside the size slider -------------
rep(ACTIVITY,
    '    var sizeValue by remember { mutableStateOf(TranslateSettings.sizeValue(activity)) }',
    '    var sizeValue by remember { mutableStateOf(TranslateSettings.sizeValue(activity)) }\n'
    '    var boldLevel by remember { mutableStateOf(TranslateSettings.boldLevel(activity)) }')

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
                    SettingsChoicePreference(
                        title = "خط عريض",
                        value = boldLevel,
                        options = listOf(
                            SettingsChoiceOption(TranslateSettings.BOLD_LIGHT, "خفيف"),
                            SettingsChoiceOption(TranslateSettings.BOLD_MEDIUM, "متوسط"),
                            SettingsChoiceOption(TranslateSettings.BOLD_STRONG, "قوي"),
                        ),
                        iconRes = R.drawable.ic_format_size,
                    ) { value ->
                        boldLevel = value
                        TranslateSettings.setBoldLevel(activity, value)
                    }
                }''')

rep(ACTIVITY,
    '                    FontPreview(activity, hasUserFont, userFontRevision, TranslateSettings.sizeScale(activity))',
    '                    FontPreview(activity, hasUserFont, userFontRevision, TranslateSettings.sizeScale(activity), TranslateSettings.boldLevel(activity))')

rep(ACTIVITY,
    '''    userFontRevision: Int,
    sizeScale: Float,
) {''',
    '''    userFontRevision: Int,
    sizeScale: Float,
    boldLevel: Int,
) {''')

rep(ACTIVITY,
    '                    fontSize = (18f * sizeScale).sp,',
    '                    fontSize = (18f * sizeScale).sp,\n'
    '                    fontWeight = when (boldLevel) {\n'
    '                        TranslateSettings.BOLD_MEDIUM -> androidx.compose.ui.text.font.FontWeight.SemiBold\n'
    '                        TranslateSettings.BOLD_STRONG -> androidx.compose.ui.text.font.FontWeight.Bold\n'
    '                        else -> androidx.compose.ui.text.font.FontWeight.Normal\n'
    '                    },')

# --- post-conditions ------------------------------------------------------
renderer = read(RENDERER)
for token in ('applyBoldLevel(boldLevel, candidates[index])', 'applyHalo(fillColor, candidates[index])',
              'boldLevel: Int = 0,', 'fillColor, boldLevel,', 'setShadowLayer(max(1.5f, size * 0.10f)'):
    if token not in renderer:
        die('renderer missing ' + token)
if 'boldLevel(context)' not in read(SETTINGS):
    die('settings missing boldLevel')
if read(RUNNER).count('TranslateSettings.boldLevel(context)') != 3:
    die('a render site is missing the level')
if 'خط عريض' not in read(ACTIVITY):
    die('the three-way choice is missing from the settings screen')

print('r76bold: three weights (خفيف/متوسط/قوي), halo in the patch colour, level carried in the render style')
