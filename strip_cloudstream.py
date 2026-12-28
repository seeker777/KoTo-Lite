"""r3: remove the Cloudstream source runtime (video-only) from the reader."""
import os, re, shutil, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
APP = 'app/src/main/kotlin'
K = APP + '/org/skepsun/kototoro'

TREES = [
    K + '/cloudstream',
    APP + '/com/lagradost',
    'app/src/main/java/com/lagradost',
    'app/src/test/kotlin/org/skepsun/kototoro/cloudstream',
    'app/src/androidTest/kotlin/org/skepsun/kototoro/cloudstream',
]

def path(rel): return os.path.join(ROOT, rel)
def rd(rel):
    with open(path(rel), encoding='utf-8') as f: return f.read()
def wr(rel, s):
    with open(path(rel), 'w', encoding='utf-8') as f: f.write(s)
def rep(rel, old, new, count=1):
    s = rd(rel)
    assert old in s, '%s: not found %r' % (rel, old[:100])
    wr(rel, s.replace(old, new, count))

for t in TREES:
    if os.path.isdir(path(t)):
        shutil.rmtree(path(t)); print('removed', t)

# --- gradle ---
s = rd('settings.gradle')
start = s.index("include(\n    ':app'")
end = s.index('// Optional desktop compatibility adapter')
mods = [':app', ':parser-api', ':backdrop', ':reader-core', ':reader-novel', ':core-db', ':core-backup',
        ':core-domain', ':core-net', ':core-source', ':core-library', ':core-ui', ':core-cloudflare',
        ':core-local', ':source-legado', ':source-tvbox']
mods = [m for m in mods if os.path.isdir(path(m[1:])) and m != ':cloudstream-shared']
lines = []
cur = '    '
for m in mods:
    piece = "'%s', " % m
    if len(cur) + len(piece) > 110:
        lines.append(cur.rstrip())
        cur = '    '
    cur += piece
lines.append(cur.rstrip().rstrip(','))
s = s[:start] + 'include(\n' + '\n'.join(lines) + '\n)\n' + s[end:]
s = re.sub(r"// Optional desktop compatibility adapter.*?if \(withDesktopApp\) include ':desktop-app'\n", '', s, flags=re.S)
s = re.sub(r"// T0\.3 offline self-built.*?\n}\n", '', s, flags=re.S)
s = s.replace("include ':ios-shared'\n", '')
s = re.sub(r"if \(providers\.gradleProperty\('withMihonIosCompat'\).*?\n}\n", '', s, flags=re.S)
wr('settings.gradle', s)

s = rd('app/build.gradle')
start = s.index('def cloudstreamSourceJar = layout.projectDirectory.file')
end = s.index('def cloudstreamRuntimeJar = files(cloudstreamSanitizedJarTask.flatMap { it.archiveFile })\n')
end += len('def cloudstreamRuntimeJar = files(cloudstreamSanitizedJarTask.flatMap { it.archiveFile })\n')
s = s[:start] + s[end:]
wr('app/build.gradle', s)
for line in (
    "\timplementation project(':cloudstream-shared')\n",
    "\timplementation cloudstreamRuntimeJar\n",
    "\timplementation 'com.fasterxml.jackson.core:jackson-databind:2.15.2'\n",
    "\timplementation 'com.fasterxml.jackson.module:jackson-module-kotlin:2.15.2'\n",
):
    rep('app/build.gradle', line, '')
s = rd('app/build.gradle')
s = re.sub(r"\t// Cloudstream's YouTube extractor.*?\n\timplementation\(libs\.newpipe\.extractor\) \{.*?\n\t\}\n", '', s, flags=re.S)
wr('app/build.gradle', s)

# --- proguard: the Cloudstream/NewPipe keeps exist only for the plugin runtime ---
s = rd('app/proguard-rules.pro')
lines = s.split('\n')
out = []
in_block = False
pat = re.compile(r'cloudstream|lagradost|schabi|newpipe|YoutubeStreamExtractor|nanojson|grack|jackson', re.I)
for l in lines:
    if in_block:
        if l.strip() == '}':
            in_block = False
        continue
    if pat.search(l):
        body = l.split('#')[0]
        if '{' in body and '}' not in body:
            in_block = True
        continue
    out.append(l)
wr('app/proguard-rules.pro', '\n'.join(out))
print('proguard: cloudstream/newpipe keeps dropped')

# --- exceptions ---
rep(K + '/core/util/ext/Throwable.kt', 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamMissingNewPipeException\n', '')
rep(K + '/core/util/ext/Throwable.kt', '    is CloudstreamMissingNewPipeException -> resources.getString(R.string.cloudstream_newpipe_required)\n', '')

# --- the plugin host activity ---
rep(K + '/core/ui/BaseComposeActivity.kt',
    'import com.lagradost.cloudstream3.MainActivity as CloudstreamHostActivity\n', 'import androidx.appcompat.app.AppCompatActivity\n')
rep(K + '/core/ui/BaseComposeActivity.kt', 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamPluginGuard\n', '')
rep(K + '/core/ui/BaseComposeActivity.kt',
    '''abstract class BaseComposeActivity :
    // Cloudstream plugins cast the context they load with to its activity.
    CloudstreamHostActivity(),
    ScreenshotPolicyHelper.ContentContainer {

    // Cloudstream plugins restart the app through the activity they loaded with; see CloudstreamPluginGuard.
    // `startActivity(Intent)` lands here too.
    override fun startActivity(intent: Intent?, options: Bundle?) {
        CloudstreamPluginGuard.checkRestart(this, intent)
        super.startActivity(intent, options)
    }
''',
    '''abstract class BaseComposeActivity :
    AppCompatActivity(),
    ScreenshotPolicyHelper.ContentContainer {
''')
rep(K + '/core/ui/BaseComposeFullscreenActivity.kt',
    'import com.lagradost.cloudstream3.MainActivity as CloudstreamHostActivity\n', 'import androidx.appcompat.app.AppCompatActivity\n')
rep(K + '/core/ui/BaseComposeFullscreenActivity.kt', 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamPluginGuard\n', '')
rep(K + '/core/ui/BaseComposeFullscreenActivity.kt',
    '''abstract class BaseComposeFullscreenActivity :
    // Cloudstream plugins cast the context they load with to its activity.
    CloudstreamHostActivity(),
    ScreenshotPolicyHelper.ContentContainer {

    // Cloudstream plugins restart the app through the activity they loaded with; see CloudstreamPluginGuard.
    // `startActivity(Intent)` lands here too.
    override fun startActivity(intent: Intent?, options: Bundle?) {
        CloudstreamPluginGuard.checkRestart(this, intent)
        super.startActivity(intent, options)
    }
''',
    '''abstract class BaseComposeFullscreenActivity :
    AppCompatActivity(),
    ScreenshotPolicyHelper.ContentContainer {
''')
rep(K + '/core/ui/util/ForegroundActivityHolder.kt', 'import com.lagradost.cloudstream3.CommonActivity\n', '')
rep(K + '/core/ui/util/ForegroundActivityHolder.kt', '    private var cloudstreamActivityRef: WeakReference<Activity>? = null\n', '')
rep(K + '/core/ui/util/ForegroundActivityHolder.kt',
    '''        activityRef = WeakReference(activity)
        cloudstreamActivityRef = WeakReference(activity)
        CommonActivity.INSTANCE.setActivityInstance(activity)
''', '        activityRef = WeakReference(activity)\n')
rep(K + '/core/ui/util/ForegroundActivityHolder.kt',
    '''        if (cloudstreamActivityRef?.get() == activity) {
            cloudstreamActivityRef = null
            CommonActivity.INSTANCE.setActivityInstance(null)
        }
''', '')

# --- BaseAppHolder ---
os.remove(path(K + '/core/BaseAppHolder.kt'))
rep(K + '/core/model/ContentSource.kt',
    '    org.skepsun.kototoro.core.BaseAppHolder.get()?.findSourceByName(name)?.let { return it }\n', '')
rep(K + '/core/parser/ContentSourceResolutionPipeline.kt', 'import org.skepsun.kototoro.core.BaseAppHolder\n', '')
rep(K + '/core/parser/ContentSourceResolutionPipeline.kt',
    '''            val globalVersion = GlobalExtensionManager.version.toLong()
            val cloudstreamVersion = (BaseAppHolder.get()?.version ?: -1).toLong()
            return (globalVersion shl 32) xor (cloudstreamVersion and 0xffffffffL)''',
    '''            val globalVersion = GlobalExtensionManager.version.toLong()
            return globalVersion shl 32''')
rep(K + '/core/ui/compose/ContentSourceUi.kt', 'import org.skepsun.kototoro.core.BaseAppHolder\n', '')
rep(K + '/core/ui/compose/ContentSourceUi.kt',
    '    source.name.startsWith("CLOUDSTREAM_") -> BaseAppHolder.get()?.findSourceByName(source.name)\n', '')

# --- BaseApp ---
rep(K + '/core/BaseApp.kt', 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamPluginGuard\n', '')
rep(K + '/core/BaseApp.kt', '        fun cloudstreamRuntimeManager(): org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager\n', '')
rep(K + '/core/BaseApp.kt',
    '''                BaseAppHolder.setCloudstreamRuntimeManager(entryPoint.cloudstreamRuntimeManager())
                entryPoint.cloudstreamRuntimeManager().initialize()
''', '')
rep(K + '/core/BaseApp.kt',
    '''    // Cloudstream plugins restart the app through `applicationContext.startActivity`; see CloudstreamPluginGuard.
    override fun startActivity(intent: Intent?) {
        CloudstreamPluginGuard.checkRestart(this, intent)
        super.startActivity(intent)
    }

    override fun startActivity(intent: Intent?, options: Bundle?) {
        CloudstreamPluginGuard.checkRestart(this, intent)
        super.startActivity(intent, options)
    }

''', '')

# --- the provider registry ---
rep(K + '/core/parser/ContentRepositoryProviderRegistry.kt',
    '    private val cloudstreamContentRepositoryProvider: org.skepsun.kototoro.cloudstream.runtime.CloudstreamContentRepositoryProvider,\n', '')
rep(K + '/core/parser/ContentRepositoryProviderRegistry.kt',
    '            cloudstreamContentRepositoryProvider,\n', '')

# --- ContentSource: no Cloudstream kind ---
for old, new in (
    ('    is org.skepsun.kototoro.ireader.model.IReaderMangaSource,\n    is org.skepsun.kototoro.cloudstream.model.CloudstreamSource -> {',
     '    is org.skepsun.kototoro.ireader.model.IReaderMangaSource -> {'),
    ('    is org.skepsun.kototoro.cloudstream.model.CloudstreamSource -> "Cloudstream"\n', ''),
    ('        is org.skepsun.kototoro.cloudstream.model.CloudstreamSource -> source.displayName\n', ''),
    ('''        is org.skepsun.kototoro.cloudstream.model.CloudstreamSource ->
            "cloudstream:${source.pluginPackageName}:${source.pluginFileName}:${source.api.name}:${source.locale}:${source.contentType.name}"
''', ''),
    ('            } else if (source.name.startsWith("CLOUDSTREAM_")) {\n                "Loading Cloudstream source..."\n', ''),
):
    rep(K + '/core/model/ContentSource.kt', old, new)
print('done')

# --- batch 2: sites that only mention the Cloudstream types ---
rep(K + '/settings/sources/unified/SourceAvailabilityProbe.kt',
    'import org.skepsun.kototoro.cloudstream.model.CloudstreamSource\n', '')
rep(K + '/settings/sources/unified/SourceAvailabilityProbe.kt',
    '''    // A missing homepage says nothing about a provider's ability to search or load content.
    if (source is CloudstreamSource && !source.api.hasMainPage) {
        return SourceTestOutcome(ContentSourceAvailability.UNKNOWN)
    }
''', '')

rep(K + '/core/parser/favicon/FaviconFetcher.kt',
    'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamContentRepository\n', '')
rep(K + '/core/parser/favicon/FaviconFetcher.kt',
    '''            is CloudstreamContentRepository -> fetchCloudstreamIcon(repo)

''', '')
s = rd(K + '/core/parser/favicon/FaviconFetcher.kt')
start = s.index('    private suspend fun fetchCloudstreamIcon(repository: CloudstreamContentRepository): FetchResult {')
end = s.index('    private suspend fun fetchAniyomiIcon(', start)
wr(K + '/core/parser/favicon/FaviconFetcher.kt', s[:start] + s[end:])
rep(K + '/core/parser/favicon/FaviconFetcher.kt',
    '                source.name.startsWith("CLOUDSTREAM_") -> R.drawable.ic_source_cloudstream\n', '')

rep(K + '/core/jsonsource/SourceGroupManager.kt',
    '''        if (source is org.skepsun.kototoro.cloudstream.model.CloudstreamSource) {
            return if (isNsfw) ContentGroup.HENTAI_VIDEO else ContentGroup.VIDEO
        }

''', '')

rep(K + '/list/domain/ListFilterOption.kt',
    '                    is org.skepsun.kototoro.cloudstream.model.CloudstreamSource -> unwrapped.displayName\n', '')

rep(K + '/core/AppModule.kt',
    '                    add(org.skepsun.kototoro.cloudstream.runtime.CloudstreamArtworkHeadersInterceptor())\n', '')

rep(K + '/settings/sources/extensions/ExternalExtensionPresentation.kt',
    '''        ExternalExtensionType.CLOUDSTREAM -> combine(
            context?.let { org.skepsun.kototoro.core.BaseAppHolder.get()?.sources } ?: flowOf(emptyList()),
            flowOf(context?.getSharedPreferences("cloudstream_plugin_versions", android.content.Context.MODE_PRIVATE)),
        ) { runtimeSources, prefs ->
            val packageSourceNames = runtimeSources
                .groupBy { it.pluginPackageName }
                .mapValues { (_, sources) -> sources.map { it.displayName }.distinct().sorted() }
''',
    '''        ExternalExtensionType.CLOUDSTREAM -> combine(
            flowOf(emptyList<Any>()),
            flowOf(context?.getSharedPreferences("cloudstream_plugin_versions", android.content.Context.MODE_PRIVATE)),
        ) { _, _ ->
            val packageSourceNames = emptyMap<String, List<String>>()
''')

# --- SourceSettingsViewModel: no plugin runtime, no plugin settings screen ---
rep(K + '/settings/sources/SourceSettingsViewModel.kt',
    'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamContentRepository\n', '')
rep(K + '/settings/sources/SourceSettingsViewModel.kt',
    'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager\n', '')
rep(K + '/settings/sources/SourceSettingsViewModel.kt',
    '    private val cloudstreamRuntimeManager: CloudstreamRuntimeManager,\n', '')
rep(K + '/settings/sources/SourceSettingsViewModel.kt',
    '''    /** The Cloudstream plugin providing this source has a settings screen of its own. */
    val hasCloudstreamPluginSettings: Boolean =
        (repository as? CloudstreamContentRepository)?.let { cloudstreamRuntimeManager.hasPluginSettings(it.source) } == true
    private var cloudstreamPluginSettingsOpened = false
''',
    '''    /** The Cloudstream runtime is gone from this build, so no source has a plugin settings screen. */
    val hasCloudstreamPluginSettings: Boolean = false
''')
rep(K + '/settings/sources/SourceSettingsViewModel.kt',
    '''            is org.skepsun.kototoro.cloudstream.runtime.CloudstreamContentRepository -> {
                browserUrl.value = repository.source.api.mainUrl.takeIf { it.isNotBlank() }
            }
''', '')
s = rd(K + '/settings/sources/SourceSettingsViewModel.kt')
start = s.index("    /** Opens the Cloudstream plugin's own settings over [activity]")
end = s.index('    override fun onCleared() {', start)
s = s[:start] + s[end:]
wr(K + '/settings/sources/SourceSettingsViewModel.kt', s)
s = rd(K + '/settings/sources/SourceSettingsViewModel.kt')
start = s.index('        if (cloudstreamPluginSettingsOpened) {')
end = s.index('        when (repository) {', start)
s = s[:start] + s[end:]
wr(K + '/settings/sources/SourceSettingsViewModel.kt', s)
print('batch 2 done')

# --- batch 3: the extension installer, catalog and backup paths ---
S = K + '/extensions/install/ExtensionInstallService.kt'
rep(S, 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamPluginCompatibility\n', '')
rep(S, 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamPluginCompatibilityChecker\n', '')
rep(S, '    private val cloudstreamRuntimeManager: org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager,\n', '')
s = rd(S)
start = s.index('        if (extension.type == ExternalExtensionType.CLOUDSTREAM) {')
end = s.index('        val ecosystem = extension.type.toLocalApkEcosystem()', start)
s = s[:start] + '''        if (extension.type == ExternalExtensionType.CLOUDSTREAM) {
            // The Cloudstream runtime is not part of this build.
            outputFile.delete()
            throw IncompatiblePluginException(
                name = extension.name,
                cause = IllegalStateException("Cloudstream plugins are not supported in this build"),
            )
        }

''' + s[end:]
wr(S, s)

S = K + '/settings/sources/extensions/ExtensionsBrowserViewModel.kt'
rep(S, '    private val cloudstreamRuntimeManager: org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager,\n', '')
rep(S, '''        val csSourceNames = cloudstreamRuntimeManager.sources.value
            .filter { it.pluginPackageName == item.pkgName }.map { it.name }
        cloudstreamRuntimeManager.initialize()
''', '        val csSourceNames = emptyList<String>()\n')

S = K + '/backups/domain/AppBackupAgent.kt'
rep(S, '''                    cloudstreamRuntimeManager = org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager(
                        context = applicationContext,
                        contentHttpClient = okhttp3.OkHttpClient(),
                        settings = appSettings,
                        solveCoordinator = entryPoint.cloudflareSolveCoordinator(),
                        clearanceSolver = entryPoint.webViewClearanceSolver(),
                        proxyProvider = entryPoint.proxyProvider(),
                    ),
''', '')
rep(S, '''                        cloudstreamRuntimeManager = org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager(
                            context = applicationContext,
                            contentHttpClient = okhttp3.OkHttpClient(),
                            settings = appSettings,
                            solveCoordinator = entryPoint.cloudflareSolveCoordinator(),
                            clearanceSolver = entryPoint.webViewClearanceSolver(),
                            proxyProvider = entryPoint.proxyProvider(),
                        ),
''', '')

S = K + '/sync/google/domain/GoogleDriveSyncRepository.kt'
rep(S, 'import org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager\n', '')
rep(S, '    private val cloudstreamRuntimeManager: Lazy<CloudstreamRuntimeManager>,\n', '')
rep(S, '            reload("cloudstream") { cloudstreamRuntimeManager.get().initialize() }',
    '            reload("cloudstream") { }')

S = K + '/explore/data/ContentSourcesRepository.kt'
rep(S, '    private val cloudstreamRuntimeManager: org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager,\n', '')
rep(S, '''                observeExternalExtensionChanges(),
                cloudstreamRuntimeManager.sources,
            ) { _, _, _ -> Unit }.collect {''',
    '''                observeExternalExtensionChanges(),
            ) { _, _ -> Unit }.collect {''')
rep(S, '                        "tsundoku=${tsundokuExtensionManager.installedExtensions.value.size} " +\n                        "cloudstream=${cloudstreamRuntimeManager.sources.value.size}"\n',
    '                        "tsundoku=${tsundokuExtensionManager.installedExtensions.value.size} "\n')
rep(S, '            cloudstreamRuntimeManager.sources.value.forEach { set.add(it) }\n', '')
rep(S, '''        val shouldIncludeCloudstream = sourceTypes == null ||
            org.skepsun.kototoro.core.jsonsource.SourceType.CLOUDSTREAM in sourceTypes

        if (shouldIncludeCloudstream) {
            val allCloudstream = cloudstreamRuntimeManager.sources.value
            val disabledNames = if (!settings.isAllSourcesEnabled) dao.findAll().filter { !it.isEnabled }.mapToSet { it.source } else emptySet<String>()
            val existingNames = result.mapToSet { it.name }
            val filteredCloudstream = allCloudstream.filter { source ->
                source.name !in existingNames &&
                    (includeDisabledSources || if (isDisabledOnly) source.name in disabledNames else source.name !in disabledNames) &&
                    (query.isNullOrEmpty() || source.displayName.contains(query, ignoreCase = true))
            }
            result.addAll(filteredCloudstream)
        }

''', '')
rep(S, '''                observeExternalExtensionChanges(),
                cloudstreamRuntimeManager.sources,
                observeLocks(),
            ) { _, _, _, locks -> locks },''',
    '''                observeExternalExtensionChanges(),
                observeLocks(),
            ) { _, _, locks -> locks },''')
rep(S, '        cloudstreamRuntimeManager.findSourceByName(this)?.let { return it }\n', '')

S = K + '/settings/sources/unified/UnifiedSourceCatalogRepository.kt'
rep(S, '    private val cloudstreamRuntimeManager: org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager,\n', '')
s = rd(S)
start = s.index('        val cloudstreamPackages = combine(')
end = s.index('        val jsonPackages = database.getJsonSourceDao()', start)
s = s[:start] + '        val cloudstreamPackages = flowOf(emptyList<UnifiedSourcePackageItem>())\n\n' + s[end:]
wr(S, s)
rep(S, '        val cloudstreamChanges = cloudstreamRuntimeManager.sources.map { Unit }\n',
    '        val cloudstreamChanges = flowOf(Unit)\n')
rep(S, '            is org.skepsun.kototoro.cloudstream.model.CloudstreamSource -> UnifiedSourceKind.CLOUDSTREAM\n', '')
rep(S, '''            is org.skepsun.kototoro.cloudstream.model.CloudstreamSource ->
                packageId(UnifiedSourceKind.CLOUDSTREAM, pluginPackageName) to pluginPackageName
''', '')
print('batch 3 done')

# --- batch 4: the last two sites ---
rep(K + '/settings/sources/unified/UnifiedSourcesViewModel.kt',
    '    private val cloudstreamRuntimeManager: org.skepsun.kototoro.cloudstream.runtime.CloudstreamRuntimeManager,\n', '')
rep(K + '/settings/sources/unified/UnifiedSourcesViewModel.kt',
    '            ExtensionRemovalLog.record(appContext, "cloudstream", packageName)\n            cloudstreamRuntimeManager.initialize()\n',
    '            ExtensionRemovalLog.record(appContext, "cloudstream", packageName)\n')
TREES.append(APP + '/java/com/lagradost')

# --- tests that covered the removed runtime ---
import os as _os
for t in (
    'app/src/test/kotlin/org/skepsun/kototoro/settings/sources/unified/SourceAvailabilityProbeTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/extensions/install/CloudstreamExtensionInstallTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/core/ui/util/ForegroundActivityHolderTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/core/parser/ContentRepositoryFactoryTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/core/jsonsource/SourceGroupManagerTest.kt',
):
    if _os.path.exists(path(t)):
        _os.remove(path(t)); print('removed test', t)
for t in (
    'app/src/test/kotlin/org/skepsun/kototoro/settings/sources/unified/UnifiedSourceCatalogRepositoryTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/settings/sources/unified/UnifiedSourceCatalogTsundokuTest.kt',
):
    s = rd(t)
    s = '\n'.join(l for l in s.split('\n') if 'CloudstreamRuntimeManager' not in l)
    wr(t, s)

# --- versionCode 1288 -> 1289 for r3 ---
s = rd('app/build.gradle')
m = re.search(r'versionCode = (\d+)', s)
code = int(m.group(1))
wr('app/build.gradle', s[:m.start()] + 'versionCode = %d' % (code + 1) + s[m.end():])
print('versionCode %d -> %d' % (code, code + 1))

for t in (
    'app/src/test/kotlin/org/skepsun/kototoro/sync/google/domain/GoogleDriveSyncPackageRestoreTest.kt',
    'app/src/test/kotlin/org/skepsun/kototoro/sync/google/domain/GoogleDriveSyncCancellationTest.kt',
):
    s = rd(t)
    s = '\n'.join(l for l in s.split('\n') if 'cloudstreamRuntimeManager' not in l)
    wr(t, s)
print('tests patched')

S = K + '/settings/sources/SourceSettingsRoute.kt'
s = rd(S)
start = s.index('        if (viewModel.hasCloudstreamPluginSettings) {')
end = s.index('        }\n', s.index('        }\n', start) + 1) + len('        }\n')
# walk to the block's closing brace at the same indentation
lines = s.split('\n')
i0 = next(i for i, l in enumerate(lines) if 'if (viewModel.hasCloudstreamPluginSettings) {' in l)
j = next(i for i in range(i0 + 1, len(lines)) if lines[i].strip() == '}' and lines[i].startswith('        }'))
del lines[i0:j + 2]
wr(S, '\n'.join(lines))
print('source settings: plugin settings row removed')
