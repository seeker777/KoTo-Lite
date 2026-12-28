package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import androidx.lifecycle.ViewModel
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.StateFlow
import org.skepsun.kototoro.parsers.model.ContentPage
import org.skepsun.kototoro.reader.domain.PageLoader
import org.skepsun.kototoro.reader.ui.pager.ReaderPage
import javax.inject.Inject

/**
 * Reader-facing entry point for the translator. The work itself runs in [TranslateRunner], so a
 * page is translated whether or not this view model is the one on screen.
 */
@HiltViewModel
class TranslateViewModel @Inject constructor(
    @ApplicationContext private val context: Context,
    private val pageLoader: PageLoader,
) : ViewModel() {

    fun stateFor(pageId: Long): StateFlow<TranslateState> = TranslateStore.flow(pageId)

    /** Show a page that is already translated on disk without any network. */
    fun hydrate(page: ContentPage) {
        TranslateRunner.hydrate(context, page.id)
    }

    fun isEnabled(): Boolean = TranslateSettings.isEnabled(context)

    fun isAuto(): Boolean = TranslateSettings.isAuto(context)

    fun request(page: ContentPage, force: Boolean = false) {
        TranslateRunner.submit(context, pageLoader, page, force)
    }

    fun prefetchNext(pages: List<ReaderPage>, current: ContentPage) {
        TranslateRunner.prefetch(context, pageLoader, pages, current)
    }

    /** Tool button: hide every translation when something is shown, otherwise translate again. */
    fun toggle(page: ContentPage?) {
        if (page == null || !TranslateSettings.isEnabled(context)) return
        if (stateFor(page.id).value is TranslateState.Done) {
            TranslateRunner.autoPaused = true
            TranslateRunner.cancelAll()
            TranslateStore.reset()
        } else {
            TranslateRunner.autoPaused = false
            request(page, force = false)
        }
    }

    fun retranslate(page: ContentPage?) {
        if (page == null) return
        TranslateRunner.autoPaused = false
        request(page, force = true)
    }

    fun retranslateChapter(pages: List<ReaderPage>, current: ContentPage) {
        if (!TranslateSettings.isEnabled(context) || pages.isEmpty()) return
        TranslateRunner.autoPaused = false
        val chapterId = pages.firstOrNull { it.id == current.id }?.chapterId ?: return
        for (page in pages) {
            if (page.chapterId != chapterId) continue
            if (page.isChapterBreak) continue
            request(page.toContentPage(), force = true)
        }
    }

    fun clearCache() {
        TranslateRunner.clear(context)
    }

    fun cacheSizeBytes(): Long = TranslateRunner.cacheSize(context)
}
