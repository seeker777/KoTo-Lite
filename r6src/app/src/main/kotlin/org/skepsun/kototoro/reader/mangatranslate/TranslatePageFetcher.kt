package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okio.source
import org.skepsun.kototoro.core.network.ContentHttpClient
import org.skepsun.kototoro.core.network.imageproxy.ImageProxyInterceptor
import org.skepsun.kototoro.core.parser.ContentRepository
import org.skepsun.kototoro.core.util.ext.ensureSuccess
import org.skepsun.kototoro.core.util.ext.toMimeTypeOrNull
import org.skepsun.kototoro.download.ui.worker.DownloadSlowdownDispatcher
import org.skepsun.kototoro.local.data.LocalStorageCache
import org.skepsun.kototoro.local.data.PageCache
import org.skepsun.kototoro.parsers.model.ContentPage
import org.skepsun.kototoro.parsers.model.ContentSource
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Loads a page image with no screen behind it.
 *
 * The reader's PageLoader belongs to the details screen's retained lifecycle, so the moment that
 * screen is gone its scope is cancelled and every page load fails. A queue of chapters outlives the
 * screen by design, so it fetches the page itself, the same way the download worker does: the
 * source's own page url, request and client first, then the shared client behind the image proxy.
 *
 * The repository and the request spacing for a source are resolved once per queue, and a fetched
 * image goes into the app's page cache, so a retry or a later read does not download it again.
 */
@Singleton
class TranslatePageFetcher @Inject constructor(
    private val repositories: ContentRepository.Factory,
    @ContentHttpClient private val okHttp: OkHttpClient,
    private val imageProxy: ImageProxyInterceptor,
    private val slowdown: DownloadSlowdownDispatcher,
    @PageCache private val pageCache: LocalStorageCache,
) {

    /** Everything about a source that a whole queue can share, resolved once. */
    private class Session(
        val source: ContentSource,
        val repository: ContentRepository,
        val spaced: Boolean,
    )

    private val sessionLock = Any()
    private var session: Session? = null

    private fun sessionFor(source: ContentSource): Session = synchronized(sessionLock) {
        val known = session
        if (known != null && known.source == source) {
            known
        } else {
            Session(source, repositories.create(source), slowdown.isEnabled(source)).also { session = it }
        }
    }

    /** The page image, or null when this source needs a path only the reader's loader has. */
    suspend fun load(source: ContentSource, page: ContentPage): Bitmap? = withContext(Dispatchers.IO) {
        runCatching { fetch(source, page) }
            .onFailure { error ->
                TranslateStore.record(
                    "queue fetch failed page=${page.id}: ${error.message ?: error::class.java.simpleName}",
                )
            }
            .getOrNull()
    }

    private suspend fun fetch(source: ContentSource, page: ContentPage): Bitmap? {
        val session = sessionFor(source)
        val repository = session.repository
        val url = repository.getPageUrl(page)
        // Local, zip and data pages have no url to fetch: the reader's loader owns those.
        if (!url.startsWith("http", ignoreCase = true)) return null
        val cacheKey = CACHE_KEY_PREFIX + page.id
        pageCache[cacheKey]?.let { cached -> decodeFile(cached)?.let { return it } }
        if (session.spaced) slowdown.delay(source)
        val request = repository.createPageRequest(url, page)
        val client = repository.getImageClient() ?: okHttp
        val response = repository.fetchPageResponse(url, page)
            ?: imageProxy.interceptPageRequest(request, client)
        return response.ensureSuccess().use { answer ->
            val body = answer.body ?: return null
            val bytes = body.bytes()
            if (bytes.isEmpty()) return null
            val mimeType = body.contentType()?.toString()?.toMimeTypeOrNull()
            runCatching { pageCache.set(cacheKey, bytes.inputStream().source(), mimeType) }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
        }
    }

    private fun decodeFile(file: File): Bitmap? = runCatching {
        BitmapFactory.decodeFile(file.absolutePath)
    }.getOrNull()

    private companion object {
        const val CACHE_KEY_PREFIX = "translation-page-"
    }
}
