package org.skepsun.kototoro.reader.mangatranslate

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.skepsun.kototoro.core.util.ext.resolveFile

/** Settings for the English to Arabic page translator. */
class TranslateSettingsActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        TranslateSettings.init(this)
        setContent {
            MaterialTheme {
                Surface {
                    TranslateSettingsScreen(this)
                }
            }
        }
    }
}

@Composable
private fun TranslateSettingsScreen(activity: ComponentActivity) {
    var enabled by remember { mutableStateOf(TranslateSettings.isEnabledGlobally(activity)) }
    var auto by remember { mutableStateOf(TranslateSettings.isAuto(activity)) }
    var prefetch by remember { mutableStateOf(TranslateSettings.prefetchCount(activity)) }
    var overlay by remember { mutableStateOf(TranslateSettings.isOverlayBackground(activity)) }
    var fontChoice by remember { mutableStateOf(TranslateSettings.font(activity)) }
    var sizeChoice by remember { mutableStateOf(TranslateSettings.size(activity)) }
    var engine by remember { mutableStateOf(TranslateSettings.engine(activity)) }
    var provider by remember { mutableStateOf(TranslateSettings.aiProvider(activity)) }
    var aiKey by remember { mutableStateOf(TranslateSettings.aiKey(activity)) }
    var model by remember { mutableStateOf(TranslateSettings.aiModel(activity)) }
    var endpoint by remember { mutableStateOf(TranslateSettings.aiEndpoint(activity)) }
    var testing by remember { mutableStateOf(false) }
    var testResult by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    var cacheSize by remember { mutableStateOf(0L) }
    var pinnedSize by remember { mutableStateOf(0L) }
    val cache = remember { TranslateCache(activity) }

    LaunchedEffect(Unit) {
        cacheSize = withContext(Dispatchers.IO) { cache.sizeBytes() }
        pinnedSize = withContext(Dispatchers.IO) { cache.pinnedBytes() }
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 24.dp),
    ) {
        Text("ترجمة الصفحات", style = MaterialTheme.typography.headlineSmall)
        Text(
            "English to Arabic page translation",
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(top = 4.dp, bottom = 16.dp),
        )
        HorizontalDivider()
        SettingRow(
            title = "ترجمة الصفحات",
            subtitle = "Translate pages from English to Arabic. Off by default.",
            checked = enabled,
        ) { value ->
            enabled = value
            TranslateSettings.setEnabled(activity, value)
        }
        val currentManga = remember { TranslateSettings.currentMangaId(activity) }
        if (currentManga != 0L) {
            var excluded by remember {
                mutableStateOf(TranslateSettings.isMangaExcluded(activity, currentManga))
            }
            SettingRow(
                title = "لا تترجم هذا المانجا",
                subtitle = "Keep this title untranslated even when translation is on.",
                checked = excluded,
                enabled = enabled,
            ) { value ->
                excluded = value
                TranslateSettings.setMangaExcluded(activity, currentManga, value)
            }
        }
        SettingRow(
            title = "ترجمة تلقائية",
            subtitle = "Translate each page as it opens, and keep the next pages ready.",
            checked = auto,
            enabled = enabled,
        ) { value ->
            auto = value
            TranslateSettings.setAuto(activity, value)
        }
        SettingRow(
            title = "تحميل الصفحات التالية",
            subtitle = "Translate the next two pages before you reach them.",
            checked = prefetch > 0,
            enabled = enabled,
        ) { value ->
            prefetch = if (value) 2 else 0
            TranslateSettings.setPrefetchCount(activity, prefetch)
        }
        SettingRow(
            title = "خلفية بيضاء",
            subtitle = "Paint a white box behind the Arabic text.",
            checked = overlay,
            enabled = enabled,
        ) { value ->
            overlay = value
            TranslateSettings.setOverlayBackground(activity, value)
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text("خط الترجمة وحجمها", style = MaterialTheme.typography.titleMedium)
        Text(
            "الخط والحجم المستخدمان في رسم الترجمة داخل البالونات.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp, bottom = 8.dp),
        )
        EngineChoice(
            title = "خط النظام",
            subtitle = "The phone's own font. This is what the app draws with today.",
            selected = fontChoice == TranslateSettings.Font.SYSTEM,
        ) {
            fontChoice = TranslateSettings.Font.SYSTEM
            TranslateSettings.setFont(activity, fontChoice)
        }
        EngineChoice(
            title = "Almarai",
            subtitle = "Rounded and bold, the closest to a manga lettering look.",
            selected = fontChoice == TranslateSettings.Font.ALMARAI,
        ) {
            fontChoice = TranslateSettings.Font.ALMARAI
            TranslateSettings.setFont(activity, fontChoice)
        }
        EngineChoice(
            title = "Amiri",
            subtitle = "Traditional naskh, lighter and more classic.",
            selected = fontChoice == TranslateSettings.Font.AMIRI,
        ) {
            fontChoice = TranslateSettings.Font.AMIRI
            TranslateSettings.setFont(activity, fontChoice)
        }
        EngineChoice(
            title = "Scheherazade New",
            subtitle = "A second naskh face, roomier and a little more traditional.",
            selected = fontChoice == TranslateSettings.Font.SCHEHERAZADE,
        ) {
            fontChoice = TranslateSettings.Font.SCHEHERAZADE
            TranslateSettings.setFont(activity, fontChoice)
        }
        EngineChoice(
            title = "Noto Naskh",
            subtitle = "Closest to Adobe Arabic in feel, and the steadiest at small sizes.",
            selected = fontChoice == TranslateSettings.Font.NOTO_NASKH,
        ) {
            fontChoice = TranslateSettings.Font.NOTO_NASKH
            TranslateSettings.setFont(activity, fontChoice)
        }
        Text(
            "حجم الترجمة",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.padding(top = 12.dp),
        )
        EngineChoice(
            title = "صغير",
            subtitle = "Small",
            selected = sizeChoice == TranslateSettings.Size.SMALL,
        ) {
            sizeChoice = TranslateSettings.Size.SMALL
            TranslateSettings.setSize(activity, sizeChoice)
        }
        EngineChoice(
            title = "عادي",
            subtitle = "Normal",
            selected = sizeChoice == TranslateSettings.Size.NORMAL,
        ) {
            sizeChoice = TranslateSettings.Size.NORMAL
            TranslateSettings.setSize(activity, sizeChoice)
        }
        EngineChoice(
            title = "كبير",
            subtitle = "Large",
            selected = sizeChoice == TranslateSettings.Size.LARGE,
        ) {
            sizeChoice = TranslateSettings.Size.LARGE
            TranslateSettings.setSize(activity, sizeChoice)
        }
        var userFontRevision by remember { mutableStateOf(0) }
        var fontImportStatus by remember { mutableStateOf("") }
        var importingFont by remember { mutableStateOf(false) }
        var showFontLicences by remember { mutableStateOf(false) }
        val hasUserFont = remember(userFontRevision) { TranslateSettings.hasUserFont(activity) }
        val pickFontFile = androidx.activity.compose.rememberLauncherForActivityResult(
            androidx.activity.result.contract.ActivityResultContracts.OpenDocument(),
        ) { uri ->
            if (uri != null) {
                importingFont = true
                scope.launch {
                    val result = withContext(Dispatchers.IO) {
                        runCatching { TranslateSettings.importUserFont(activity, uri) }
                    }
                    importingFont = false
                    if (result.isSuccess) {
                        fontChoice = TranslateSettings.Font.USER
                        userFontRevision++
                        fontImportStatus = "تم تحميل خطك."
                    } else {
                        fontImportStatus = "تعذّر تحميل هذا الخط. لم يتغيّر خطك السابق."
                        TranslateStore.record("font import failed, previous font kept")
                    }
                }
            }
        }
        EngineChoice(
            title = "خط من جهازك",
            subtitle = if (hasUserFont) {
                "Your own font file, kept on the phone and never uploaded."
            } else {
                "Pick a font file from your storage. It stays on your phone."
            },
            selected = fontChoice == TranslateSettings.Font.USER,
        ) {
            if (!importingFont) pickFontFile.launch(arrayOf("*/*"))
        }
        if (hasUserFont) {
            EngineChoice(
                title = "إزالة خطك",
                subtitle = "Forget the font you picked and go back to the system font.",
                selected = false,
            ) {
                if (!importingFont) {
                    TranslateSettings.clearUserFont(activity)
                    fontChoice = TranslateSettings.font(activity)
                    userFontRevision++
                    fontImportStatus = ""
                }
            }
        }
        if (fontImportStatus.isNotEmpty()) Text(fontImportStatus, style = MaterialTheme.typography.bodySmall)
        androidx.compose.material3.TextButton(onClick = { showFontLicences = true }) {
            Text("تراخيص الخطوط المضمّنة (SIL Open Font License 1.1)")
        }
        if (showFontLicences) {
            val text = remember {
                listOf("almarai", "amiri", "notonaskharabic", "scheherazade").joinToString("\n\n") { face ->
                    activity.assets.open("fonts/licenses/$face.txt").bufferedReader().use { it.readText() }
                }
            }
            androidx.compose.material3.AlertDialog(
                onDismissRequest = { showFontLicences = false },
                title = { Text("تراخيص الخطوط") },
                text = { Text(text, modifier = Modifier.verticalScroll(rememberScrollState())) },
                confirmButton = {
                    androidx.compose.material3.TextButton(onClick = { showFontLicences = false }) { Text("إغلاق") }
                },
            )
        }
        Text(
            "معاينة كل الخطوط",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.padding(top = 12.dp),
        )
        val assetFonts = remember {
            mapOf(
                TranslateSettings.Font.ALMARAI to "fonts/almarai_bold.ttf",
                TranslateSettings.Font.AMIRI to "fonts/amiri_bold.ttf",
                TranslateSettings.Font.NOTO_NASKH to "fonts/noto_naskh_bold.ttf",
                TranslateSettings.Font.SCHEHERAZADE to "fonts/scheherazade_bold.ttf",
            )
        }
        val previewOptions = TranslateSettings.Font.entries.filter {
            it != TranslateSettings.Font.USER || hasUserFont
        }
        previewOptions.forEach { option ->
            val family = remember(option, userFontRevision) {
                val path = assetFonts[option]
                if (option == TranslateSettings.Font.USER) {
                    runCatching {
                        androidx.compose.ui.text.font.FontFamily(
                            androidx.compose.ui.text.font.Font(
                                TranslateSettings.userFontFile(activity),
                            ),
                        )
                    }.getOrDefault(androidx.compose.ui.text.font.FontFamily.Default)
                } else if (path == null) {
                    androidx.compose.ui.text.font.FontFamily.Default
                } else {
                    runCatching {
                        androidx.compose.ui.text.font.FontFamily(
                            androidx.compose.ui.text.font.Font(path, activity.assets),
                        )
                    }.getOrDefault(androidx.compose.ui.text.font.FontFamily.Default)
                }
            }
            Text(
                "بسم الله الرحمن الرحيم - " + option.name.lowercase().replace('_', ' '),
                style = MaterialTheme.typography.bodyLarge.copy(
                    fontFamily = family,
                    fontSize = (18f * sizeChoice.scale).sp,
                ),
                modifier = Modifier.padding(top = 6.dp),
            )
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text("محرك الترجمة", style = MaterialTheme.typography.titleMedium)
        Text(
            "Fast is the free keyless engine. AI uses your own key. Hybrid draws the fast translation " +
                "first and replaces it with the AI one when it arrives.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp, bottom = 8.dp),
        )
        EngineChoice(
            title = "سريع (بدون مفتاح)",
            subtitle = "Fast, free, keyless.",
            selected = engine == TranslateEngine.FAST,
        ) { engine = TranslateEngine.FAST; TranslateSettings.setEngine(activity, TranslateEngine.FAST) }
        EngineChoice(
            title = "ذكاء اصطناعي",
            subtitle = "AI only, with your key.",
            selected = engine == TranslateEngine.AI,
        ) { engine = TranslateEngine.AI; TranslateSettings.setEngine(activity, TranslateEngine.AI) }
        EngineChoice(
            title = "هجين (الأسرع والأفضل)",
            subtitle = "Fast first, then the AI version replaces it.",
            selected = engine == TranslateEngine.HYBRID,
        ) { engine = TranslateEngine.HYBRID; TranslateSettings.setEngine(activity, TranslateEngine.HYBRID) }
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text("مفتاح الذكاء الاصطناعي", style = MaterialTheme.typography.titleMedium)
        Text(
            "المفتاح بيتخزن على الموبايل بس، في إعدادات التطبيق، ومش بيتبعت لأي حد غير خدمة الترجمة اللي انت اختارتها.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp),
        )
        Text(
            "The key stays on this phone, in the app's own settings. It is sent only to the translation " +
                "service you pick below.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp, bottom = 8.dp),
        )
        OutlinedTextField(
            value = aiKey,
            onValueChange = { aiKey = it; TranslateSettings.setAiKey(activity, it) },
            label = { Text("API key") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
        )
        EngineChoice(
            title = "Gemini",
            subtitle = "Google AI Studio key.",
            selected = provider == AiProvider.GEMINI,
        ) { provider = AiProvider.GEMINI; TranslateSettings.setAiProvider(activity, AiProvider.GEMINI) }
        EngineChoice(
            title = "OpenAI-compatible",
            subtitle = "Any endpoint that speaks the OpenAI chat API.",
            selected = provider == AiProvider.OPENAI,
        ) { provider = AiProvider.OPENAI; TranslateSettings.setAiProvider(activity, AiProvider.OPENAI) }
        OutlinedTextField(
            value = model,
            onValueChange = { model = it; TranslateSettings.setAiModel(activity, it) },
            label = { Text("Model") },
            singleLine = true,
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 8.dp),
        )
        if (provider == AiProvider.OPENAI) {
            OutlinedTextField(
                value = endpoint,
                onValueChange = { endpoint = it; TranslateSettings.setAiEndpoint(activity, it) },
                label = { Text("Endpoint") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp),
            )
        }
        Button(
            onClick = {
                testing = true
                testResult = "..."
                val config = AiConfig(
                    provider = provider,
                    model = model.ifBlank {
                        if (provider == AiProvider.GEMINI) {
                            TranslateSettings.DEFAULT_GEMINI_MODEL
                        } else {
                            TranslateSettings.DEFAULT_OPENAI_MODEL
                        }
                    },
                    endpoint = endpoint.ifBlank { TranslateSettings.DEFAULT_OPENAI_ENDPOINT },
                    apiKey = aiKey,
                )
                scope.launch {
                    testResult = try {
                        val sample = AiTranslator().translateOne(
                            config,
                            "Whether it works or not, you should keep going at him!",
                        )
                        sample.ifBlank { "empty answer" }
                    } catch (e: Throwable) {
                        "failed: ${e.message}"
                    } finally {
                        testing = false
                    }
                }
            },
            enabled = !testing,
            modifier = Modifier.padding(top = 12.dp),
        ) {
            Text(if (testing) "جاري الاختبار..." else "اختبار الترجمة")
        }
        if (testResult.isNotEmpty()) {
            Text(
                testResult,
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.padding(top = 8.dp),
            )
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text(
            "المحرك: Google Lens للتعرف على النص وGoogle Translate للترجمة. مجاني ومن غير مفتاح أو حساب. " +
                "الصفحات تتبعت لجوجل وقت الترجمة.",
            style = MaterialTheme.typography.bodyMedium,
        )
        Text(
            "Engine: keyless Google Lens OCR plus Google Translate. Free, no key, no account. " +
                "Page images are sent to Google when a page is translated.",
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
                Button(
                    onClick = {
                        TranslateRunner.translateChapter(activity, chapter)
                    },
                    enabled = chapterState?.running != true,
                ) {
                    Text("ترجمة الفصل كله")
                }
                if (chapterState?.running == true) {
                    Button(
                        onClick = { TranslateRunner.cancelChapter() },
                        modifier = Modifier.padding(start = 12.dp),
                    ) {
                        Text("إلغاء")
                    }
                }
            }
            chapterState?.let { state ->
                Text(
                    "اتترجم %d من %d صفحة%s".format(
                        state.done,
                        state.total,
                        if (state.failed > 0) " (فشل ${state.failed})" else "",
                    ),
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.padding(top = 8.dp),
                )
            }
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text("مكان ملفات الترجمة", style = MaterialTheme.typography.titleMedium)
        Text(
            "الصفحات المترجمة بتتحفظ هنا، زي مكان تنزيل الفصول: تقدر تختار مجلد من الموبايل.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp),
        )
        Text(
            "Where translated pages are kept. Pick a folder on the phone, the same way the chapter " +
                "download folder is picked.",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 2.dp, bottom = 8.dp),
        )
        var storagePath by remember { mutableStateOf(TranslateSettings.storageRoot(activity).absolutePath) }
        var storageIsDefault by remember { mutableStateOf(TranslateSettings.isDefaultStorage(activity)) }
        var storageBusy by remember { mutableStateOf(false) }
        var storageStatus by remember { mutableStateOf("") }
        var storageNeedsPermission by remember { mutableStateOf(false) }
        Text(
            if (storageIsDefault) "ذاكرة التطبيق" else storagePath,
            style = MaterialTheme.typography.bodyMedium,
        )
        val refreshSizes: suspend () -> Unit = {
            cacheSize = withContext(Dispatchers.IO) { cache.sizeBytes() }
            pinnedSize = withContext(Dispatchers.IO) { cache.pinnedBytes() }
        }
        val pickStorageFolder = androidx.activity.compose.rememberLauncherForActivityResult(
            androidx.activity.result.contract.ActivityResultContracts.OpenDocumentTree(),
        ) { uri ->
            if (uri != null && !storageBusy) {
                storageBusy = true
                storageStatus = "جاري نقل ملفات الترجمة..."
                scope.launch {
                    val result = withContext(Dispatchers.IO) {
                        runCatching {
                            runCatching {
                                activity.contentResolver.takePersistableUriPermission(
                                    uri,
                                    android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or
                                        android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION,
                                )
                            }
                            val dir = uri.resolveFile(activity) ?: error("not a folder on this phone")
                            require(TranslateSettings.isUsableStorageRoot(dir)) { "folder is not writable" }
                            val moved = cache.relocateTo(dir)
                            TranslateSettings.setStorageRoot(activity, dir)
                            moved
                        }
                    }
                    storageBusy = false
                    result.onSuccess { moved ->
                        storagePath = TranslateSettings.storageRoot(activity).absolutePath
                        storageIsDefault = TranslateSettings.isDefaultStorage(activity)
                        storageStatus = if (moved > 0) {
                            "تم نقل $moved ملف للمكان الجديد. افتح الفصل تاني عشان يترسم من هناك."
                        } else {
                            "تم اختيار المكان."
                        }
                        storageNeedsPermission = false
                        refreshSizes()
                    }.onFailure { error ->
                        storageStatus = "المكان ده مش قابل للكتابة. اختَر مجلد تاني، أو امنح التطبيق صلاحية كل الملفات."
                        storageNeedsPermission = true
                        TranslateStore.record("storage change failed: ${error.message}")
                    }
                }
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Button(
                onClick = { if (!storageBusy) pickStorageFolder.launch(null) },
                enabled = !storageBusy,
                modifier = Modifier.padding(top = 8.dp),
            ) {
                Text("تغيير المكان")
            }
            if (!storageIsDefault) {
                Button(
                    onClick = {
                        if (!storageBusy) {
                            storageBusy = true
                            storageStatus = "جاري نقل ملفات الترجمة..."
                            scope.launch {
                                val result = withContext(Dispatchers.IO) {
                                    runCatching {
                                        val target = TranslateSettings.defaultStorageRoot(activity)
                                        val moved = cache.relocateTo(target)
                                        TranslateSettings.setStorageRoot(activity, null)
                                        moved
                                    }
                                }
                                storageBusy = false
                                result.onSuccess { moved ->
                                    storagePath = TranslateSettings.storageRoot(activity).absolutePath
                                    storageIsDefault = true
                                    storageStatus = if (moved > 0) {
                                        "تم نقل $moved ملف لذاكرة التطبيق. افتح الفصل تاني عشان يترسم من هناك."
                                    } else {
                                        ""
                                    }
                                    refreshSizes()
                                }.onFailure {
                                    storageStatus = "تعذّر النقل. الملفات لسه في مكانها."
                                }
                            }
                        }
                    },
                    enabled = !storageBusy,
                    modifier = Modifier.padding(top = 8.dp, start = 12.dp),
                ) {
                    Text("رجوع لذاكرة التطبيق")
                }
            }
        }
        if (storageStatus.isNotEmpty()) {
            Text(
                storageStatus,
                style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.padding(top = 6.dp),
            )
        }
        if (storageNeedsPermission) {
            androidx.compose.material3.TextButton(onClick = {
                runCatching {
                    activity.startActivity(
                        android.content.Intent(
                            android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                            android.net.Uri.parse("package:" + activity.packageName),
                        ),
                    )
                }
            }) {
                Text("صلاحية كل الملفات")
            }
        }
        HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))
        Text(
            "الصفحات المترجمة: %.1f ميجا (منها %.1f ميجا مثبتة)".format(
                cacheSize / (1024f * 1024f),
                pinnedSize / (1024f * 1024f),
            ),
            style = MaterialTheme.typography.bodyMedium,
        )
        // One tap puts the trail and the per-page timings on the clipboard, so a slow chapter can
        // be read back instead of guessed at.
        Button(
            onClick = {
                runCatching {
                    val clipboard = activity.getSystemService(android.content.Context.CLIPBOARD_SERVICE)
                        as? android.content.ClipboardManager
                    clipboard?.setPrimaryClip(
                        android.content.ClipData.newPlainText("translate trail", TranslateStore.trailText()),
                    )
                    android.widget.Toast.makeText(
                        activity,
                        "تم نسخ سجل الترجمة",
                        android.widget.Toast.LENGTH_SHORT,
                    ).show()
                }
            },
            modifier = Modifier.padding(top = 8.dp),
        ) {
            Text("نسخ سجل الترجمة")
        }
        Button(
            onClick = {
                cache.clear()
                cacheSize = 0L
                pinnedSize = 0L
            },
            modifier = Modifier.padding(top = 8.dp),
        ) {
            Text("مسح الصفحات المترجمة")
        }
    }
}

@Composable
private fun EngineChoice(
    title: String,
    subtitle: String,
    selected: Boolean,
    onSelect: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = selected, onClick = onSelect)
        Column(modifier = Modifier.padding(start = 4.dp)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            Text(subtitle, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun SettingRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    enabled: Boolean = true,
    onChange: (Boolean) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 16.dp)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            Text(
                subtitle,
                style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.padding(top = 2.dp),
            )
        }
        Switch(checked = checked, onCheckedChange = onChange, enabled = enabled)
    }
}
