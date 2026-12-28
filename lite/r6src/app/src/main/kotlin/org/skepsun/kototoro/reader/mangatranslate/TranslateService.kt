package org.skepsun.kototoro.reader.mangatranslate

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Keeps a chapter translation alive while the app is in the background or the screen is off, and
 * shows its progress as the foreground notification. The translation itself runs in
 * [TranslateRunner]; this service is what stops Android from freezing that work.
 */
class TranslateService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var watch: Job? = null
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startInForeground(0, 0)
        acquireWakeLock()
        if (watch == null) {
            watch = scope.launch {
                TranslateRunner.chapterState.collect { state ->
                    if (state != null && state.running) {
                        startInForeground(
                            state.done,
                            state.total,
                            state.chapterIndex,
                            state.chapterCount,
                            state.queueBase,
                            state.queueTotal,
                        )
                        refreshWakeLock()
                    } else if (!TranslateRunner.isQueueActive()) {
                        // Between two chapters of a queue the service stays up: dropping it there
                        // is what let Android freeze the rest of the queue.
                        stopSelf()
                    }
                }
            }
        }
        if (!TranslateRunner.isQueueActive() && TranslateRunner.chapterState.value?.running != true) {
            val pending = TranslateSettings.pendingChapters(this)
            if (pending.isNotEmpty()) {
                TranslateStore.record("service restart with ${pending.size} pending chapter(s)")
                scope.launch {
                    delay(IDLE_GRACE_MS)
                    if (!TranslateRunner.isQueueActive() && TranslateRunner.chapterState.value?.running != true) {
                        stopSelf()
                    }
                }
            }
        }
        return START_STICKY
    }

    private fun startInForeground(
        done: Int,
        total: Int,
        chapterIndex: Int = 0,
        chapterCount: Int = 0,
        queueBase: Int = 0,
        queueTotal: Int = 0,
    ) {
        val notification = TranslateProgressNotifier.build(
            this, done, total, chapterIndex, chapterCount, queueBase, queueTotal,
        )
        runCatching {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ServiceCompat.startForeground(
                    this,
                    TranslateProgressNotifier.NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC,
                )
            } else {
                startForeground(TranslateProgressNotifier.NOTIFICATION_ID, notification)
            }
        }
    }

    private fun acquireWakeLock() {
        if (wakeLock?.isHeld == true) return
        val power = getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return
        wakeLock = runCatching {
            power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "kotolite:chapter-translation").apply {
                setReferenceCounted(false)
                acquire(WAKE_LOCK_MS)
            }
        }.getOrNull()
    }

    /** A queue of chapters can outlast one timeout: take the lock again as each chapter moves on. */
    private fun refreshWakeLock() {
        val lock = wakeLock
        if (lock == null) {
            acquireWakeLock()
            return
        }
        runCatching {
            if (lock.isHeld) lock.release()
            lock.acquire(WAKE_LOCK_MS)
        }
    }

    override fun onDestroy() {
        watch?.cancel()
        watch = null
        runCatching { if (wakeLock?.isHeld == true) wakeLock?.release() }
        wakeLock = null
        scope.cancel()
        TranslateProgressNotifier.cancel(this)
        super.onDestroy()
    }

    companion object {

        const val WAKE_LOCK_MS = 6L * 60L * 60L * 1000L
        const val IDLE_GRACE_MS = 60_000L

        fun start(context: Context) {
            runCatching {
                ContextCompat.startForegroundService(
                    context,
                    Intent(context, TranslateService::class.java),
                )
            }.onFailure { error ->
                TranslateStore.record(
                    "foreground start refused: ${error.message ?: error::class.java.simpleName}",
                )
            }
        }

        fun stop(context: Context) {
            runCatching { context.stopService(Intent(context, TranslateService::class.java)) }
        }
    }
}
