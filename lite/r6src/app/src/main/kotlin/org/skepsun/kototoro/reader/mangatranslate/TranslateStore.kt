package org.skepsun.kototoro.reader.mangatranslate

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.util.concurrent.ConcurrentHashMap

/**
 * Page states and a short trail of what happened, shared process-wide. The reader reads the state
 * from here and the translation job writes it here, so a recreated view model or a second
 * composition can never leave the reader looking at a different map.
 */
object TranslateStore {

    private val states = ConcurrentHashMap<Long, MutableStateFlow<TranslateState>>()
    private val trail = ArrayDeque<String>()
    private val timings = ArrayDeque<String>()

    fun flow(pageId: Long): StateFlow<TranslateState> = mutable(pageId)

    fun mutable(pageId: Long): MutableStateFlow<TranslateState> =
        states.getOrPut(pageId) { MutableStateFlow(TranslateState.Idle) }

    fun set(pageId: Long, state: TranslateState) {
        mutable(pageId).value = state
    }

    fun all(): List<Pair<Long, TranslateState>> = states.map { it.key to it.value.value }

    fun reset() {
        for (flow in states.values) flow.value = TranslateState.Idle
    }

    fun record(line: String) {
        synchronized(trail) {
            trail.addLast(line)
            while (trail.size > 14) trail.removeFirst()
        }
    }

    /**
     * Where a page's time went. Kept apart from the trail and much longer, so one chapter can be
     * read back line by line instead of being guessed at.
     */
    fun timing(line: String) {
        synchronized(timings) {
            timings.addLast(line)
            while (timings.size > TIMING_LINES) timings.removeFirst()
        }
    }

    fun timingText(): String = synchronized(timings) { timings.joinToString("\n") }

    fun trailText(): String {
        val head = synchronized(trail) { trail.joinToString("\n") }
        val body = timingText()
        return if (body.isEmpty()) head else head + "\n\n" + body
    }

    private const val TIMING_LINES = 60
}

fun TranslateState.label(): String = when (this) {
    TranslateState.Idle -> "idle"
    TranslateState.Skipped -> "skipped"
    TranslateState.Loading -> "loading"
    is TranslateState.Done -> "done blocks=${blocks.size}"
    is TranslateState.Failed -> "failed: $message"
}
