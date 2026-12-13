package org.skepsun.kototoro.reader.mangatranslate

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import org.skepsun.kototoro.core.network.ContentHttpClient
import org.skepsun.kototoro.core.network.imageproxy.ImageProxyInterceptor
import org.skepsun.kototoro.core.parser.ContentRepository
import org.skepsun.kototoro.core.util.ext.ensureSuccess
import org.skepsun.kototoro.download.ui.worker.DownloadSlowdownDispatcher
import org.skepsun.kototoro.parsers.model.ContentPage
import org.skepsun.kototoro.parsers.model.ContentSource
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Loads a page image with no screen behind it.
 *
 * The reader's PageLoader belongs to the details screen's retained lifecycle, so the moment that
 * screen is gone its scope is cancelled and every page load fails. A queue of chapters outlives the
 * screen by design, so it fetches the page itself, the same way the download worker does: the
 * source's own page url, request and client first, then the shared client behind the image proxy.
 */
@Singleton
class TranslatePageFetcher @Inject constructor(
    private val repositories: ContentRepository.Factory,
    @ContentHttpClient private val okHttp: OkHttpClient,
    private val imageProxy: ImageProxyInterceptor,
    private val slowdown: DownloadSlowdownDispatcher,
) {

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
        val repository = repositories.create(source)
        val url = repository.getPageUrl(page)
        // Local, zip and data pages have no url to fetch: the reader's loader owns those.
        if (!url.startsWith("http", ignoreCase = true)) return null
        slowdown.delay(repository.source)
        val request = repository.createPageRequest(url, page)
        val client = repository.getImageClient() ?: okHttp
        val response = repository.fetchPageResponse(url, page)
            ?: imageProxy.interceptPageRequest(request, client)
        return response.ensureSuccess().use { answer ->
            answer.body?.byteStream()?.use { stream -> BitmapFactory.decodeStream(stream) }
        }
    }
}
