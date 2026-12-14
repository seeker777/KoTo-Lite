package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.skepsun.kototoro.parsers.model.ContentPage
import org.skepsun.kototoro.parsers.model.ContentSource
import org.skepsun.kototoro.reader.domain.PageLoader
import org.skepsun.kototoro.reader.ui.pager.ReaderPage
import java.util.concurrent.ConcurrentHashMap
import java.io.File
import kotlin.math.roundToInt

/**
 * Runs the page translations. It lives outside any view model and outside any composable, so a
 * page is translated whenever the reader shows it, whichever renderer draws it.
 *
 * Two engines: the keyless one always runs, and when the user brought a key the AI engine runs on
 * top of it. In hybrid mode the fast page is drawn first and the AI page replaces it silently.
 */
object TranslateRunner {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val engine = PageTranslationEngine(MlKitOcrEngine())
    private val ai = AiTranslator()
    private val jobs = ConcurrentHashMap<Long, Job>()
    /** Reader pages: two at a time, the way the reader has always worked. */
    private val readerPages = Semaphore(READER_CONCURRENCY)

    /** A chapter run gets its own slots, so a queue can never make a reader page wait. */
    private val queuePages = Semaphore(QUEUE_CONCURRENCY)

    @Volatile
    private var cache: TranslateCache? = null

    @Volatile
    var autoPaused: Boolean = false

    /** Set after the AI endpoint answers 429 so the next pages do not hammer it. */
    @Volatile
    private var aiPausedUntil: Long = 0L

    /** Remembered from the reader pipeline, so a whole chapter can be translated without a view. */
    @Volatile
    private var loader: PageLoader? = null

    private val chapterStateFlow = MutableStateFlow<ChapterState?>(null)
    val chapterState: StateFlow<ChapterState?> = chapterStateFlow

    /** How many chapter queues are running. One foreground service covers a whole queue. */
    private val queueDepth = java.util.concurrent.atomic.AtomicInteger(0)
    private val queueActiveFlow = MutableStateFlow(false)
    val queueActive: StateFlow<Boolean> = queueActiveFlow

    /** A chapter waiting in a queue, with the pages already loaded for it. */
    data class ChapterBatch(val chapterId: Long, val pages: List<ContentPage>)

    @Volatile
    private var chapterJob: Job? = null

    /** Fetches a page with no screen behind it: the queue's fallback when the reader's loader is gone. */
    @Volatile
    private var pageFetcher: TranslatePageFetcher? = null

    @Volatile
    private var pageSource: ContentSource? = null

    /** Set when a chapter could not load a single page, so the rest of the queue stops with it. */
    @Volatile
    private var queueAborted: Boolean = false

    data class ChapterState(
        val total: Int,
        val done: Int,
        val failed: Int,
        val running: Boolean,
        /** 1-based position of this chapter in the queue, and the queue size. Zero when alone. */
        val chapterIndex: Int = 0,
        val chapterCount: Int = 0,
        /** Pages finished before this chapter and pages in the whole queue, for the progress bar. */
        val queueBase: Int = 0,
        val queueTotal: Int = 0,
    )

    @Volatile
    private var appContext: Context? = null

    private fun cache(context: Context): TranslateCache {
        appContext = context.applicationContext
        cache?.let { return it }
        synchronized(this) {
            cache?.let { return it }
            return TranslateCache(context.applicationContext).also { cache = it }
        }
    }

    fun isEnabled(context: Context): Boolean = TranslateSettings.isEnabled(context)

    private fun aiConfig(context: Context): AiConfig? {
        if (TranslateSettings.engine(context) == TranslateEngine.FAST) return null
        val key = TranslateSettings.aiKey(context)
        if (key.isBlank()) return null
        return AiConfig(
            provider = TranslateSettings.aiProvider(context),
            model = TranslateSettings.aiModel(context),
            endpoint = TranslateSettings.aiEndpoint(context),
            apiKey = key,
        )
    }

    private fun aiTag(config: AiConfig): String = "ai:${config.provider.name.lowercase()}:${config.model}"

    /** The translated page if it is already on the disk, without any network. */
    fun hydrate(context: Context, pageId: Long): TranslateState {
        val current = TranslateStore.mutable(pageId).value
        if (current is TranslateState.Done) {
            if (current.imageUri.isReadable()) return current
            // The file behind a remembered translation went missing: forget it and fall back to
            // the original page. A translation must never stop a chapter from opening.
            TranslateStore.mutable(pageId).value = TranslateState.Idle
            TranslateStore.record("stale translation page=$pageId dropped")
        }
        if (!TranslateSettings.isEnabled(context)) return current
        val overlay = TranslateSettings.isOverlayBackground(context)
        val store = cache(context)
        val config = aiConfig(context)
        // The AI page wins over the fast one when both are stored for this page.
        if (config != null) {
            store.read(store.key(pageId, overlay, aiTag(config)))?.let { hit ->
                val done = TranslateState.Done(hit.first, hit.second)
                TranslateStore.set(pageId, done)
                TranslateStore.record("cache hit page=$pageId ai")
                return done
            }
        }
        val hit = store.read(store.key(pageId, overlay, FAST_TAG)) ?: return current
        val done = TranslateState.Done(hit.first, hit.second)
        TranslateStore.set(pageId, done)
        TranslateStore.record("cache hit page=$pageId fast")
        return done
    }

    /** Reuses saved translations on reopen after a font or size change, including offline. */
    suspend fun refreshSavedDrawing(context: Context, pageId: Long, original: Uri) = withContext(Dispatchers.IO) {
        if (autoPaused || !TranslateSettings.isEnabled(context)) return@withContext
        val overlay = TranslateSettings.isOverlayBackground(context)
        val store = cache(context)
        val aiKey = aiConfig(context)?.let { store.key(pageId, overlay, aiTag(it)) }
        val fastKey = store.key(pageId, overlay, FAST_TAG)
        val key = aiKey?.takeIf { store.read(it) != null } ?: fastKey
        if (store.isRenderCurrent(key)) return@withContext
        val hit = store.read(key) ?: return@withContext
        if (hit.first.isEmpty()) return@withContext
        val source = decode(context, original) ?: return@withContext
        try {
            val style = TranslateSettings.renderStyle(context)
            val (image, _) = TranslateRenderer.render(
                source, hit.first, overlay, TranslateSettings.typeface(context), TranslateSettings.size(context).scale,
            )
            try {
                if (TranslateSettings.renderStyle(context) == style) {
                    val uri = store.write(key, hit.first, image, pinned = store.isPinned(key), renderStyle = style)
                    TranslateStore.set(pageId, TranslateState.Done(hit.first, uri))
                }
            } finally {
                if (image !== source) image.recycle()
            }
        } finally {
            source.recycle()
        }
    }

    /** The uri the reader should draw for this page, translated when we have it and it is readable. */
    fun translatedUri(context: Context, pageId: Long): Uri? {
        if (autoPaused || !TranslateSettings.isEnabled(context)) return null
        val done = hydrate(context, pageId) as? TranslateState.Done ?: return null
        if (done.imageUri.isReadable()) return done.imageUri
        TranslateStore.mutable(pageId).value = TranslateState.Idle
        TranslateStore.record("stale translation page=$pageId dropped")
        return null
    }

    /** Whether a translated file is still there, for the reader pipeline to check. */
    fun isUriReadable(uri: Uri): Boolean = uri.isReadable()

    private fun Uri.isReadable(): Boolean = runCatching {
        if (scheme != "file") return@runCatching true
        val path = path ?: return@runCatching false
        File(path).isFile
    }.getOrDefault(true)

    /**
     * Restores a chapter's mark from pages that are already stored, without translating anything.
     * Used once after an update, so a chapter translated before the fix shows as translated again.
     */
    fun rebuildChapter(context: Context, chapterId: Long, pageIds: List<Long>) {
        if (pageIds.isEmpty()) return
        val store = cache(context)
        val found = pageIds.count { store.findKey(it) != null }
        if (found == 0) return
        store.writeManifest(chapterId, pageIds)
        if (found == pageIds.size) {
            for (pageId in pageIds) {
                store.findKey(pageId)?.let(store::promote)
            }
            store.markChapterDone(chapterId, pageIds.size)
            ChapterTranslationStatus.set(
                chapterId,
                ChapterTranslationStatus.Status(
                    ChapterTranslationStatus.State.DONE,
                    pageIds.size,
                    pageIds.size,
                ),
            )
        } else {
            ChapterTranslationStatus.set(
                chapterId,
                ChapterTranslationStatus.Status(
                    ChapterTranslationStatus.State.PARTIAL,
                    found,
                    pageIds.size,
                ),
            )
        }
        TranslateStore.record("rebuild chapter=$chapterId $found/${pageIds.size}")
    }

    /** Forgets one chapter's translation, so it can be translated again from scratch. */
    fun clearChapter(context: Context, chapterId: Long) {
        val store = cache(context)
        val removed = store.clearChapter(chapterId)
        ChapterTranslationStatus.clear(chapterId)
        TranslateStore.record("chapter cleared chapter=$chapterId pages=$removed")
        TranslateNotice.show(context, "Chapter translation cleared")
    }

    fun submit(context: Context, loader: PageLoader, page: ContentPage, force: Boolean = false) {
        this.loader = loader
        if (!TranslateSettings.isEnabled(context)) return
        if (autoPaused && !force) return
        val state = TranslateStore.mutable(page.id)
        val current = state.value
        if (!force && (current is TranslateState.Loading || current is TranslateState.Done || current is TranslateState.Skipped)) return
        if (jobs[page.id]?.isActive == true) return
        state.value = TranslateState.Loading
        TranslateStore.record("request page=${page.id} engine=${TranslateSettings.engine(context)}")
        val job = scope.launch {
            try {
                withTimeout(PAGE_TIMEOUT_MS) {
                    runPage(context, loader, page, force, state, pinned = false)
                }
            } catch (e: kotlinx.coroutines.TimeoutCancellationException) {
                state.value = TranslateState.Idle
                TranslateStore.record("page timeout page=${page.id}")
            }
        }
        jobs[page.id] = job
    }

    private suspend fun runPage(
        context: Context,
        loader: PageLoader,
        page: ContentPage,
        force: Boolean,
        state: MutableStateFlow<TranslateState>,
        pinned: Boolean,
        fastOnly: Boolean = false,
        reuseBlocks: List<TranslateBlock>? = null,
        preloaded: Bitmap? = null,
        queued: Boolean = false,
    ) {
        val store = cache(context)
        val overlay = TranslateSettings.isOverlayBackground(context)
        val config = if (fastOnly || reuseBlocks != null) null else aiConfig(context)
        val mode = if (fastOnly) TranslateEngine.FAST else TranslateSettings.engine(context)
        var bitmap: Bitmap? = null
        val startedAt = System.currentTimeMillis()
        val gate = if (queued) queuePages else readerPages
        var waitMs = 0L
        var fetchMs = 0L
        var ocrMs = 0L
        var translateMs = 0L
        var renderMs = 0L
        try {
            val waitStarted = System.currentTimeMillis()
            gate.withPermit {
                waitMs = System.currentTimeMillis() - waitStarted
                if (!force) {
                    val hit = hydrate(context, page.id) as? TranslateState.Done
                    if (hit != null) {
                        state.value = hit
                        preloaded?.let { if (!it.isRecycled) it.recycle() }
                        return@withPermit
                    }
                }
                val fetchStarted = System.currentTimeMillis()
                val loaded = preloaded?.takeIf { !it.isRecycled } ?: loadBitmap(context, loader, page)
                fetchMs = System.currentTimeMillis() - fetchStarted
                val page_ = loaded ?: throw IllegalStateException("page image is not available")
                bitmap = page_
                val rawBlocks = reuseBlocks ?: run {
                    val ocrStarted = System.currentTimeMillis()
                    val read = engine.read(page_, TranslateSettings.SOURCE_LANGUAGE, priority = !queued)
                    ocrMs += System.currentTimeMillis() - ocrStarted
                    read
                }
                val blocks = engine.dedupe(rawBlocks)
                if (blocks.size != rawBlocks.size) {
                    TranslateStore.record("deduped ${rawBlocks.size}->${blocks.size} page=${page.id}")
                }
                if (blocks.sumOf { block -> block.original.count { it.isLetter() } } < MIN_OCR_LETTERS) {
                    // No usable text: draw the original, do not contact either translator, and
                    // remember it so this page is settled rather than pending for ever.
                    state.value = TranslateState.Skipped
                    store.markNoText(page.id)
                    TranslateStore.record("no text recognised, settled page=${page.id}")
                    return@withPermit
                }

                if (mode != TranslateEngine.AI) {
                    val fastBlocks = reuseBlocks ?: run {
                        val translateStarted = System.currentTimeMillis()
                        val translatedBlocks = engine.translateBlocks(
                            blocks,
                            TranslateSettings.SOURCE_LANGUAGE,
                            TranslateSettings.TARGET_LANGUAGE,
                        )
                        translateMs += System.currentTimeMillis() - translateStarted
                        translatedBlocks
                    }
                    if (fastBlocks.isEmpty()) throw IllegalStateException("no text found on this page")
                    val renderStarted = System.currentTimeMillis()
                    publish(context, page_, page.id, fastBlocks, overlay, store.key(page.id, overlay, FAST_TAG), state, "fast", pinned)
                    renderMs += System.currentTimeMillis() - renderStarted
                }

                if (config != null) {
                    if (mode == TranslateEngine.AI) {
                        // nothing was drawn yet: the AI answer is the only page
                    }
                    if (System.currentTimeMillis() < aiPausedUntil) {
                        TranslateStore.record("ai skipped page=${page.id} rate limited")
                        if (mode == TranslateEngine.AI) throw IllegalStateException("ai rate limited")
                        return@withPermit
                    }
                    val translated = try {
                        val translateStarted = System.currentTimeMillis()
                        ai.translate(config, blocks.map { it.original }).also {
                            translateMs += System.currentTimeMillis() - translateStarted
                        }
                    } catch (e: Throwable) {
                        TranslateStore.record("ai failed page=${page.id}: ${e.message}")
                        if (e.message?.contains("429") == true) {
                            aiPausedUntil = System.currentTimeMillis() + AI_PAUSE_MS
                        }
                        if (mode == TranslateEngine.AI) throw e
                        return@withPermit
                    }
                    val aiBlocks = blocks.mapIndexedNotNull { index, block ->
                        val text = translated.getOrNull(index)?.trim().orEmpty()
                        if (text.isBlank()) null else block.copy(translated = text)
                    }
                    if (aiBlocks.isEmpty()) return@withPermit
                    val aiRenderStarted = System.currentTimeMillis()
                    publish(
                        context,
                        page_,
                        page.id,
                        aiBlocks,
                        overlay,
                        store.key(page.id, overlay, aiTag(config)),
                        state,
                        "ai ${config.model}",
                        pinned,
                    )
                    renderMs += System.currentTimeMillis() - aiRenderStarted
                    TranslateStore.record("ai page=${page.id} model=${config.model} bubbles=${aiBlocks.size}")
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            state.value = TranslateState.Failed(e.message ?: "translation failed")
            TranslateStore.record("failed page=${page.id}: ${e.message ?: e::class.java.simpleName}")
        } finally {
            bitmap?.let { if (!it.isRecycled) it.recycle() }
            jobs.remove(page.id)
            // Where the page's time went, so a slow queue can be read back instead of guessed at.
            TranslateStore.timing(
                "page=${page.id} wait=${waitMs} fetch=${fetchMs} ocr=${ocrMs} tr=${translateMs} " +
                    "render=${renderMs} total=${System.currentTimeMillis() - startedAt}",
            )
        }
    }

    private fun publish(
        context: Context,
        source: Bitmap,
        pageId: Long,
        blocks: List<TranslateBlock>,
        overlay: Boolean,
        key: String,
        state: MutableStateFlow<TranslateState>,
        tag: String,
        pinned: Boolean,
    ) {
        val store = cache(context)
        val style = TranslateSettings.renderStyle(context)
        val (rendered, report) = TranslateRenderer.render(
            source,
            blocks,
            overlay,
            TranslateSettings.typeface(context),
            TranslateSettings.size(context).scale,
        )
        TranslateStore.record(
            "render page=$pageId $tag ${report.pageWidth}x${report.pageHeight} " +
                "drawn=${report.drawn}/${report.total} size=${report.lastTextSize.roundToInt()} " +
                "rect=${report.lastLeft},${report.lastTop},${report.lastRight},${report.lastBottom}",
        )
        val uri = store.write(key, blocks, rendered, pinned, style)
        if (rendered !== source) rendered.recycle()
        state.value = TranslateState.Done(blocks, uri)
        TranslateStore.record("done page=$pageId blocks=${blocks.size} $tag")
        if (!pinned) {
            // A chapter read translated end to end is worth keeping, and it should show as
            // translated on its row just like a chapter translated in one go.
            promoteFinishedChapter(context, pageId)
        }
    }

    /** A page finished while reading: the chapter may now be complete, so record and keep it. */
    private fun promoteFinishedChapter(context: Context, pageId: Long) {
        val pages = ReaderPageListHolder.pages
        if (pages.isEmpty()) return
        val chapterId = pages.firstOrNull { it.id == pageId }?.chapterId ?: return
        val chapterPages = pages.filter { it.chapterId == chapterId && !it.isChapterBreak }
        if (chapterPages.isEmpty()) return
        cache(context).writeManifest(chapterId, chapterPages.map { it.id })
        ChapterTranslationStatus.reconcile(context, listOf(chapterId))
    }

    /**
     * The reader publishes its page list here. It records which pages belong to the chapter, so a
     * chapter that was read translated can be recognised from the chapter list alone, and it checks
     * the chapter the reader just opened.
     */
    fun onReaderPages(pages: List<ReaderPage>) {
        val context = appContext ?: return
        if (pages.isEmpty()) return
        val signature = pages.size * 31 + (pages.first().chapterId.hashCode()) + pages.last().id.hashCode()
        if (signature == lastPagesSignature) return
        lastPagesSignature = signature
        val store = cache(context)
        val byChapter = pages.filter { !it.isChapterBreak }.groupBy { it.chapterId }
        for ((chapterId, chapterPages) in byChapter) {
            store.writeManifest(chapterId, chapterPages.map { it.id })
        }
        ChapterTranslationStatus.reconcile(context, byChapter.keys)
    }

    @Volatile
    private var lastPagesSignature: Int = 0

    /**
     * One page of a chapter run. A page that fails is retried once, then given up on: it keeps the
     * original and the chapter moves on. Nothing here is allowed to throw, so one bad bubble can
     * never stop a queue.
     */
    private enum class PageOutcome { DONE, SKIPPED, FAILED }

    private suspend fun translateOnePage(
        context: Context,
        loader: PageLoader,
        page: ContentPage,
        pinned: Boolean,
        preloaded: Bitmap? = null,
    ): PageOutcome {
        val store = cache(context)
        val overlay = TranslateSettings.isOverlayBackground(context)
        if (store.hasNoText(page.id)) {
            // Read once, no usable text: settled, so it is not downloaded and read again.
            preloaded?.let { if (!it.isRecycled) it.recycle() }
            return PageOutcome.DONE
        }
        val cachedKey = store.key(page.id, overlay, FAST_TAG)
        val cached = store.read(cachedKey)
        if (cached != null && store.isRenderCurrent(cachedKey)) {
            if (pinned) store.promote(cachedKey)
            hydrate(context, page.id)
            preloaded?.let { if (!it.isRecycled) it.recycle() }
            return PageOutcome.DONE
        }
        // A page translated by an older renderer keeps its translation: only the drawing is redone.
        val reuse = cached?.first
        repeat(2) { attempt ->
            val state = TranslateStore.mutable(page.id)
            if (state.value is TranslateState.Done) {
                preloaded?.let { if (!it.isRecycled) it.recycle() }
                return PageOutcome.DONE
            }
            if (state.value is TranslateState.Skipped) {
                preloaded?.let { if (!it.isRecycled) it.recycle() }
                return PageOutcome.SKIPPED
            }
            state.value = TranslateState.Loading
            var error: Throwable? = null
            try {
                withTimeout(PAGE_TIMEOUT_MS) {
                    runPage(
                        context,
                        loader,
                        page,
                        reuse != null,
                        state,
                        pinned,
                        fastOnly = true,
                        reuseBlocks = reuse,
                        preloaded = if (attempt == 0) preloaded else null,
                        queued = true,
                    )
                }
            } catch (e: kotlinx.coroutines.TimeoutCancellationException) {
                error = e
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                error = e
            }
            if (state.value is TranslateState.Done) return PageOutcome.DONE
            if (state.value is TranslateState.Skipped) return PageOutcome.SKIPPED
            error?.let {
                TranslateStore.record(
                    "page retry page=${page.id} attempt=${attempt + 1}: ${it.message ?: it::class.java.simpleName}",
                )
            }
        }
        // Given up: the reader draws the original page for it.
        TranslateStore.mutable(page.id).value = TranslateState.Idle
        TranslateStore.record("page given up page=${page.id}")
        return PageOutcome.FAILED
    }

    /** Translates the pages after the current one, so they are ready before he reaches them. */
    fun prefetch(context: Context, loader: PageLoader, pages: List<ReaderPage>, current: ContentPage) {
        if (!TranslateSettings.isEnabled(context)) return
        val config = aiConfig(context)
        // The AI engine costs money and rate limit, so it never runs more than two pages ahead.
        val count = if (config != null) minOf(TranslateSettings.prefetchCount(context), 2) else TranslateSettings.prefetchCount(context)
        if (count <= 0) return
        val index = pages.indexOfFirst { it.id == current.id }
        if (index < 0) return
        var added = 0
        var i = index + 1
        while (i < pages.size && added < count) {
            val next = pages[i]
            if (!next.isChapterBreak) {
                submit(context, loader, next.toContentPage())
                added++
            }
            i++
        }
    }

    /**
     * Translates every page of a chapter with the fast engine and pins the result, so a downloaded
     * chapter reads translated offline. Suspend: chapters queue one after another.
     */
    suspend fun translateChapterPages(
        context: Context,
        loader: PageLoader,
        chapterId: Long,
        pages: List<ContentPage>,
        notify: Boolean = true,
        mangaId: Long = TranslateSettings.currentMangaId(context),
        chapterIndex: Int = 0,
        chapterCount: Int = 0,
        queueBase: Int = 0,
        queueTotal: Int = 0,
    ) {
        if (pages.isEmpty()) return
        if (!TranslateSettings.isEnabledGlobally(context) || TranslateSettings.isMangaExcluded(context, mangaId)) return
        this.loader = loader
        val chapterStore = cache(context)
        val overlayFlag = TranslateSettings.isOverlayBackground(context)
        val missing = pages.filter { page ->
            val key = chapterStore.key(page.id, overlayFlag, FAST_TAG)
            if (chapterStore.hasNoText(page.id)) return@filter false
            chapterStore.read(key) == null || !chapterStore.isRenderCurrent(key)
        }
        if (missing.isEmpty()) {
            // Nothing left to do: keep what is there and say so, instead of a tap that does nothing.
            pages.forEach { chapterStore.promote(chapterStore.key(it.id, overlayFlag, FAST_TAG)) }
            chapterStore.writeManifest(chapterId, pages.map { it.id })
            chapterStore.markChapterDone(chapterId, pages.size)
            TranslateSettings.removePendingChapter(context, chapterId)
            ChapterTranslationStatus.set(
                chapterId,
                ChapterTranslationStatus.Status(
                    ChapterTranslationStatus.State.DONE,
                    pages.size,
                    pages.size,
                ),
            )
            TranslateStore.record("chapter already translated chapter=$chapterId")
            if (notify) TranslateNotice.show(context, "Chapter already translated")
            return
        }
        val startedAt = System.currentTimeMillis()
        TranslateSettings.addPendingChapter(context, chapterId)
        // The page list is written before the first page, so a chapter that finished with pages it
        // could not translate still knows its own shape after a restart.
        cache(context).writeManifest(chapterId, pages.map { it.id })
        // A queue already owns the service; a single chapter has to start it itself.
        if (!isQueueActive()) TranslateService.start(context)
        TranslateStore.record("chapter start chapter=$chapterId pages=${pages.size}")
        ChapterTranslationStatus.set(
            chapterId,
            ChapterTranslationStatus.Status(ChapterTranslationStatus.State.RUNNING, 0, pages.size),
        )
        chapterStateFlow.value = ChapterState(
            pages.size, 0, 0, true, chapterIndex, chapterCount, queueBase, queueTotal,
        )
        TranslateProgressNotifier.progress(
            context, 0, pages.size, chapterIndex, chapterCount, queueBase, queueTotal,
        )
        // Pages that were already translated count as done before the work starts.
        var done = pages.size - missing.size
        var failed = 0
        var skipped = 0
        chapterStateFlow.value = ChapterState(
            pages.size, done, 0, true, chapterIndex, chapterCount, queueBase, queueTotal,
        )
        TranslateProgressNotifier.progress(
            context, done, pages.size, chapterIndex, chapterCount, queueBase, queueTotal,
        )
        val updates = Mutex()
        try {
            coroutineScope {
                // One page is fetched while the workers translate the ones before it, so the
                // download no longer sits on the critical path of every page.
                val images = Channel<Pair<ContentPage, Deferred<Bitmap?>>>(capacity = 1)
                launch {
                    try {
                        for (page in missing) {
                            images.send(page to async(Dispatchers.IO) { loadBitmap(context, loader, page) })
                        }
                    } finally {
                        images.close()
                    }
                }
                repeat(minOf(PAGE_WORKERS, missing.size)) {
                    launch {
                        for ((page, image) in images) {
                            val preloaded = runCatching { image.await() }.getOrNull()
                            val outcome = runCatching {
                                translateOnePage(context, loader, page, pinned = true, preloaded = preloaded)
                            }.getOrDefault(PageOutcome.FAILED)
                            updates.withLock {
                                when (outcome) {
                                    PageOutcome.DONE -> done++
                                    PageOutcome.SKIPPED -> skipped++
                                    PageOutcome.FAILED -> failed++
                                }
                                ChapterTranslationStatus.set(
                                    chapterId,
                                    ChapterTranslationStatus.Status(
                                        ChapterTranslationStatus.State.RUNNING,
                                        done,
                                        pages.size,
                                    ),
                                )
                                chapterStateFlow.value = ChapterState(
                                    pages.size,
                                    done,
                                    failed,
                                    true,
                                    chapterIndex,
                                    chapterCount,
                                    queueBase,
                                    queueTotal,
                                )
                                TranslateProgressNotifier.progress(
                                    context,
                                    done,
                                    pages.size,
                                    chapterIndex,
                                    chapterCount,
                                    queueBase,
                                    queueTotal,
                                )
                            }
                        }
                    }
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            TranslateStore.record(
                "chapter error chapter=$chapterId: ${e.message ?: e::class.java.simpleName}",
            )
        } finally {
            // A tap must look like it did something even when the pages were already stored.
            val elapsed = System.currentTimeMillis() - startedAt
            if (elapsed < MIN_VISIBLE_MS) {
                runCatching { delay(MIN_VISIBLE_MS - elapsed) }
            }
            val complete = failed == 0 && done == pages.size
            ChapterTranslationStatus.set(
                chapterId,
                ChapterTranslationStatus.Status(
                    if (complete) ChapterTranslationStatus.State.DONE else ChapterTranslationStatus.State.PARTIAL,
                    done,
                    pages.size,
                ),
            )
            if (complete) {
                cache(context).markChapterDone(chapterId, pages.size)
            }
            // Finished, even with pages that failed: only a run that never reached this point is
            // still pending, so a partial chapter is never picked up again on its own.
            TranslateSettings.removePendingChapter(context, chapterId)
            chapterStateFlow.value = ChapterState(
                pages.size, done, failed, false, chapterIndex, chapterCount, queueBase, queueTotal,
            )
            // A chapter that could not load one single page is not a translation. Say it, and stop
            // the queue instead of walking through the rest of it and reporting nothing.
            val unusable = done == 0 && skipped == 0 && failed > 0
            if (unusable) {
                queueAborted = true
                TranslateStore.record("chapter unusable chapter=$chapterId failed=$failed")
                TranslateProgressNotifier.cancel(context)
                TranslateNotice.show(context, "مقدرتش أترجم الفصل — مقدرتش أحمّل الصفحات")
            } else if (done > 0) {
                TranslateProgressNotifier.finished(context, done, pages.size)
            } else {
                TranslateProgressNotifier.cancel(context)
            }
            TranslateStore.record("chapter done chapter=$chapterId $done/${pages.size} failed=$failed")
            if (notify) {
                val missingPages = pages.size - done
                TranslateNotice.show(
                    context,
                    when {
                        missingPages <= 0 -> "Chapter translated"
                        done == 0 -> "Chapter could not be translated"
                        else -> "Chapter translated, $missingPages page(s) missing"
                    },
                )
            }
            if ((done == pages.size || failed > 0) && !isQueueActive()) {
                TranslateService.stop(context)
            }
        }
    }

    /**
     * Translates a batch of chapters under one foreground service and one wake lock, on this
     * object's own scope, so leaving the screen that started it does not cancel the queue and the
     * app is never left without a foreground service between two chapters.
     */
    fun translateChapters(
        context: Context,
        pageLoader: PageLoader,
        mangaId: Long,
        batch: List<ChapterBatch>,
        source: ContentSource? = null,
        fetcher: TranslatePageFetcher? = null,
    ) {
        if (batch.isEmpty()) return
        val app = context.applicationContext
        this.loader = pageLoader
        this.pageSource = source
        if (fetcher != null) this.pageFetcher = fetcher
        // Only the chapters that will actually run are numbered, so the count never jumps over the
        // ones that were already translated.
        val runnable = batch.filter {
            it.pages.isNotEmpty() && !ChapterTranslationStatus.isDone(it.chapterId)
        }
        if (runnable.isEmpty()) return
        val queueTotal = runnable.sumOf { it.pages.size }
        scope.launch {
            queueAborted = false
            beginQueue(app)
            var queueBase = 0
            try {
                for ((index, chapter) in runnable.withIndex()) {
                    if (queueAborted) {
                        TranslateStore.record("queue stopped after chapter=${chapter.chapterId}")
                        break
                    }
                    try {
                        translateChapterPages(
                            app,
                            pageLoader,
                            chapter.chapterId,
                            chapter.pages,
                            notify = runnable.size == 1,
                            mangaId = mangaId,
                            chapterIndex = index + 1,
                            chapterCount = runnable.size,
                            queueBase = queueBase,
                            queueTotal = queueTotal,
                        )
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Throwable) {
                        TranslateStore.record(
                            "queue chapter=${chapter.chapterId} failed: ${e.message ?: e::class.java.simpleName}",
                        )
                    }
                    queueBase += chapter.pages.size
                }
            } finally {
                endQueue(app)
            }
        }
    }

    /** Whether a queue is running, so the service does not stop between two chapters of it. */
    fun isQueueActive(): Boolean = queueDepth.get() > 0

    private fun beginQueue(context: Context) {
        if (queueDepth.incrementAndGet() == 1) {
            queueActiveFlow.value = true
            TranslateService.start(context)
            TranslateStore.record("queue start")
        }
    }

    private fun endQueue(context: Context) {
        if (queueDepth.decrementAndGet() <= 0) {
            queueDepth.set(0)
            queueActiveFlow.value = false
            TranslateStore.record("queue end")
            TranslateService.stop(context)
        }
    }

    /** The settings-screen door: translate the chapter the reader currently has open. */
    fun translateChapter(context: Context, pages: List<ReaderPage>) {
        val pageLoader = loader ?: run {
            TranslateStore.record("chapter: no loader yet")
            return
        }
        val targets = pages.filter { !it.isChapterBreak }
        if (targets.isEmpty()) return
        val chapterId = targets.first().chapterId
        val content = targets.map { it.toContentPage() }
        scope.launch {
            translateChapterPages(context, pageLoader, chapterId, content)
        }
    }

    fun cancelChapter() {
        chapterJob?.cancel()
        chapterJob = null
        chapterStateFlow.value = chapterStateFlow.value?.copy(running = false)
        TranslateStore.record("chapter cancelled")
    }

    /** Whether the phone has a network, so a page is not held back waiting for a translation. */
    fun isOnline(context: Context): Boolean = runCatching {
        val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? android.net.ConnectivityManager
            ?: return true
        val capabilities = manager.getNetworkCapabilities(manager.activeNetwork) ?: return false
        capabilities.hasCapability(android.net.NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }.getOrDefault(true)

    fun pinnedBytes(context: Context): Long = cache(context).pinnedBytes()

    fun cancelAll() {
        jobs.values.forEach { it.cancel() }
        jobs.clear()
    }

    fun clear(context: Context) {
        cancelAll()
        TranslateStore.reset()
        scope.launch(Dispatchers.IO) { cache(context).clear() }
    }

    fun cacheSize(context: Context): Long = cache(context).sizeBytes()

    private suspend fun loadBitmap(context: Context, loader: PageLoader, page: ContentPage): Bitmap? =
        withContext(Dispatchers.IO) {
            val uri = runCatching { loader.loadPage(page, force = false) }.getOrNull()
            if (uri != null) {
                decode(context, uri)?.let { return@withContext it }
                val converted = runCatching { loader.convertBimap(uri) }.getOrNull()
                if (converted != null && converted != uri) {
                    decode(context, converted)?.let { return@withContext it }
                }
            }
            // The reader's loader dies with the details screen: its scope is cancelled and every
            // page fails. The queue keeps its own way to the page, so it does not stop there.
            val fetcher = pageFetcher ?: return@withContext null
            fetcher.load(pageSource ?: page.source, page)
        }

    private fun decode(context: Context, uri: Uri): Bitmap? = runCatching {
        if (uri.scheme == "file") {
            BitmapFactory.decodeFile(uri.path)
        } else {
            context.contentResolver.openInputStream(uri)?.use { stream ->
                BitmapFactory.decodeStream(stream)
            }
        }
    }.getOrNull()

    /** Pages translated at the same time in a chapter run. */
    private const val PAGE_WORKERS = 3

    /** Pages translated at the same time while reading: unchanged from before the queue existed. */
    private const val READER_CONCURRENCY = 2

    /** Slots a chapter run may use: its own, separate from the reader's. */
    private const val QUEUE_CONCURRENCY = 3

    private const val MIN_OCR_LETTERS = 5
    private const val FAST_TAG = "fast"
    private const val AI_PAUSE_MS = 60_000L

    /** A page that has not finished by then is a page that will not finish: give up and move on. */
    private const val PAGE_TIMEOUT_MS = 90_000L

    /** How long the ring stays on the row at least, so a fast run still reads as a run. */
    private const val MIN_VISIBLE_MS = 500L
}
