package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.util.concurrent.ConcurrentHashMap

/**
 * Whether a chapter is translated, so the chapter list can say so at a glance.
 * Live state comes from the runner; finished chapters are remembered on the phone.
 */
object ChapterTranslationStatus {

    enum class State {
        RUNNING,
        DONE,
        PARTIAL,
    }

    data class Status(
        val state: State,
        val done: Int,
        val total: Int,
    ) {
        val progress: Float?
            get() = if (total > 0 && state != State.DONE) done.toFloat() / total else null
    }

    private val state = MutableStateFlow<Map<Long, Status>>(emptyMap())
    val flow: StateFlow<Map<Long, Status>> = state

    fun get(chapterId: Long): Status? = state.value[chapterId]

    fun isDone(chapterId: Long): Boolean = get(chapterId)?.state == State.DONE

    /** Whether this chapter has anything translated at all, so it can be cleared. */
    fun hasTranslation(chapterId: Long): Boolean {
        val status = get(chapterId) ?: return false
        return status.state == State.DONE || status.state == State.PARTIAL
    }

    fun set(chapterId: Long, status: Status) {
        state.value = state.value + (chapterId to status)
    }

    fun clear(chapterId: Long) {
        state.value = state.value - chapterId
        checked.remove(chapterId)
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val checking = ConcurrentHashMap.newKeySet<Long>()

    /** Chapters already checked in this process: the store only grows while a chapter is running. */
    private val checked = ConcurrentHashMap.newKeySet<Long>()

    /**
     * Marks a chapter translated when every one of its pages already has a translation, so a chapter
     * that was read translated counts as translated without translating it again. Chapters are only
     * checked once a page list is known for them, and a chapter that is not complete is left alone.
     */
    fun reconcile(context: Context, chapterIds: Collection<Long>) {
        if (chapterIds.isEmpty()) return
        val cache = TranslateCache(context.applicationContext)
        // A chapter that is being translated right now keeps its running state, and a chapter that
        // was checked already is not checked again: reconciliation only fills in what nothing else
        // is tracking.
        val todo = chapterIds.filter { chapterId ->
            val live = state.value[chapterId]?.state == State.RUNNING
            !live && !isDone(chapterId) && chapterId !in checked && checking.add(chapterId)
        }
        if (todo.isEmpty()) return
        // One pass on one thread. A coroutine per chapter, each asking the disk about every page of
        // that chapter, is what made a details screen with hundreds of translated chapters wait.
        scope.launch {
            for (chapterId in todo) {
                try {
                    val pages = cache.manifest(chapterId) ?: continue
                    if (pages.isEmpty()) continue
                    val keys = cache.storedKeys(pages)
                    // A page that was read and had no text is settled: it counts as far as the
                    // chapter is concerned, otherwise a chapter with a picture-only page could
                    // never look translated.
                    val found = keys.count { it != null } + cache.settledPages(pages)
                    if (found == 0) continue
                    if (found < pages.size) {
                        // Half a chapter is worth knowing about: the row shows how far it got, and
                        // tapping the button again translates only what is missing.
                        set(chapterId, Status(State.PARTIAL, found, pages.size))
                        TranslateStore.record("partial chapter=$chapterId $found/${pages.size}")
                        continue
                    }
                    for (key in keys) {
                        key?.let(cache::promote)
                    }
                    cache.markChapterDone(chapterId, pages.size)
                    set(chapterId, Status(State.DONE, pages.size, pages.size))
                    TranslateStore.record("reconciled chapter=$chapterId pages=${pages.size}")
                } catch (e: Exception) {
                    TranslateStore.record("reconcile failed chapter=$chapterId: ${e.message ?: e::class.java.simpleName}")
                } finally {
                    checked.add(chapterId)
                    checking.remove(chapterId)
                }
            }
        }
    }

    /** Fills in chapters that were translated in an earlier session. */
    fun prime(context: Context, chapterIds: Collection<Long>) {
        // A row must never look busy for a job that is not running any more.
        if (TranslateRunner.chapterState.value?.running != true) {
            val stale = state.value.filterValues { it.state == State.RUNNING }
            if (stale.isNotEmpty()) {
                state.value = state.value - stale.keys
            }
        }
        val known = state.value
        val missing = chapterIds.filter { it !in known }
        if (missing.isEmpty()) return
        val cache = TranslateCache(context.applicationContext)
        val found = missing.mapNotNull { id ->
            if (!cache.isChapterDone(id)) return@mapNotNull null
            val pages = cache.chapterPageCount(id)
            id to Status(State.DONE, pages, pages)
        }
        if (found.isNotEmpty()) {
            state.value = state.value + found.toMap()
        }
    }
}
