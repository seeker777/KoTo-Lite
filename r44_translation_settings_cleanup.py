#!/usr/bin/env python3
"""KoTo Lite r44: the translation settings screen keeps only its controls.

Ahmed circled three areas of the translation settings screen that are not
important to him: the engine explanation paragraph (on-device ML Kit OCR,
page images never leave the phone), the "translate the whole chapter"
heading with its explanation and its "open a chapter first" hint, and the
"status of last pages" diagnostic section that printed the trail on screen.

All three texts go. Nothing that works goes with them: the whole-chapter
section holds a real action (the translate button, its cancel button and
the progress line, shown while a chapter is open), so the action stays and
only the heading, explanation and hint around it are removed; with no
chapter open the section now shows nothing instead of the hint. The
diagnostic trail itself is untouched internally (the copy-log button still
copies it, and r43's load timings still record into it); only its on-screen
display, and the once-a-second loop that refreshed it, are removed.
"""
import sys

SETTINGS = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/TranslateSettingsActivity.kt'
GRADLE = 'app/build.gradle'


def die(message):
    print('r44: ' + message)
    sys.exit(1)


def read(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:70], found))
    write(path, text.replace(old, new))


def need(path, fragment):
    if fragment not in read(path):
        die('%s: missing %r' % (path, fragment))


def absent(path, fragment):
    if fragment in read(path):
        die('%s: still contains %r' % (path, fragment))


need(SETTINGS, 'Page images never leave the phone')
need(SETTINGS, 'TranslateRunner.translateChapter(activity, chapter)')
need(SETTINGS, 'حالة آخر الصفحات')

# ---------------- 1. the engine paragraph and the whole-chapter texts go,
# ----------------    the whole-chapter action stays

rep(
    SETTINGS,
    '''        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text(
            "المحرك: التعرف على النص بيحصل على الموبايل نفسه (ML Kit)، فصورة الصفحة مش بتطلع من الجهاز. " +
                "النص بس هو اللي بيتبعت لخدمة ترجمة مجانية على النت.",
            style = MaterialTheme.typography.bodyMedium,
        )
        Text(
            "Engine: on-device ML Kit text recognition. Page images never leave the phone; " +
                "only the recognized text is sent to a free translation service.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 8.dp),
        )
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text("ترجمة الفصل كله", style = MaterialTheme.typography.titleMedium)
        Text(
            "الفصل اللي انت فيه بيترجم كله ويتحفظ على الموبايل، فتقدر تقراه مترجم وانت أوفلاين. " +
                "الشغل بياخد وقت ويشتغل في الخلفية وانت بتقرا.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp),
        )
        Text(
            "The whole chapter is translated and kept on the phone, so it reads translated offline. " +
                "It runs in the background while you read.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp, bottom = 8.dp),
        )
        val chapter = remember { org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.pages }
        val chapterState by TranslateRunner.chapterState.collectAsState()
        if (chapter.isEmpty()) {
            Text(
                "افتح فصل الأول، وبعدها ارجع هنا.",
                style = MaterialTheme.typography.bodySmall,
            )
        } else {
            if (engine != TranslateEngine.FAST) {
                Text(
                    "الفصل كله بيترجم بالمحرك السريع، لأن حد الذكاء الاصطناعي اليومي مش بيكفي فصل كامل.",
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(bottom = 8.dp),
                )
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
''',
    '''        val chapter = remember { org.skepsun.kototoro.reader.mangatranslate.ReaderPageListHolder.pages }
        val chapterState by TranslateRunner.chapterState.collectAsState()
        if (chapter.isNotEmpty()) {
            HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
''',
)

# ---------------- 2. the on-screen diagnostic status goes (the trail itself
# ----------------    stays: the copy-log button still copies it)

rep(
    SETTINGS,
    '''        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text("حالة آخر الصفحات", style = MaterialTheme.typography.bodyMedium)
        var diagnostics by remember { mutableStateOf("...") }
        LaunchedEffect(Unit) {
            while (true) {
                val pages = org.skepsun.kototoro.reader.mangatranslate.TranslateStore.all().takeLast(5)
                val head = if (pages.isEmpty()) {
                    "لا توجد صفحة اترجمت في الجلسة دي"
                } else {
                    pages.joinToString("\\n") { (id, state) ->
                        val file = (state as? org.skepsun.kototoro.reader.mangatranslate.TranslateState.Done)?.imageUri
                        val suffix = if (file == null) {
                            ""
                        } else {
                            val f = java.io.File(file.path ?: "")
                            " file=${f.name} exists=${f.exists()} bytes=${f.length()}"
                        }
                        "page $id: ${state.label()}$suffix"
                    }
                }
                val trail = org.skepsun.kototoro.reader.mangatranslate.TranslateStore.trailText()
                diagnostics = head + "\\n" + trail
                delay(1000L)
            }
        }
        Text(diagnostics, style = MaterialTheme.typography.bodySmall)
    }
}
''',
    '''    }
}
''',
)

# the refresh loop was the only user of delay
rep(SETTINGS, 'import kotlinx.coroutines.delay\n', '')

# ---------------- 3. checks: circled texts gone, every control still there

absent(SETTINGS, 'Page images never leave the phone')
absent(SETTINGS, 'reads translated offline')
absent(SETTINGS, 'افتح فصل الأول')
absent(SETTINGS, 'حالة آخر الصفحات')
absent(SETTINGS, 'لا توجد صفحة اترجمت في الجلسة دي')
absent(SETTINGS, 'diagnostics')

need(SETTINGS, 'label = { Text("API key") }')
need(SETTINGS, 'title = "Gemini"')
need(SETTINGS, 'title = "OpenAI-compatible"')
need(SETTINGS, 'label = { Text("Model") }')
need(SETTINGS, 'اختبار الترجمة')
need(SETTINGS, 'TranslateRunner.translateChapter(activity, chapter)')
need(SETTINGS, 'TranslateRunner.cancelChapter()')
need(SETTINGS, 'مكان ملفات الترجمة')
need(SETTINGS, 'تغيير المكان')
need(SETTINGS, 'الصفحات المترجمة: %.1f ميجا')
need(SETTINGS, 'نسخ سجل الترجمة')
need(SETTINGS, 'TranslateStore.trailText()')
need(SETTINGS, 'مسح الصفحات المترجمة')

# the button label is the one remaining "ترجمة الفصل كله"
if read(SETTINGS).count('ترجمة الفصل كله') != 1:
    die('%s: expected only the whole-chapter button label to remain' % SETTINGS)

rep(GRADLE, '\t\tversionCode = 1329', '\t\tversionCode = 1330')

print('r44: translation settings cleaned up, versionCode 1330')
