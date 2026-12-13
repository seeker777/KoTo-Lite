package org.skepsun.kototoro.reader.mangatranslate

import android.app.PendingIntent
import android.content.Context
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.PendingIntentCompat
import org.skepsun.kototoro.R
import org.skepsun.kototoro.core.util.ext.checkNotificationPermission

/**
 * One notification that follows a chapter translation, updated in place. It disappears when the
 * queue is empty, and turns into a short finished notice when the chapter is done.
 */
object TranslateProgressNotifier {

    private const val CHANNEL_ID = "translation"
    const val NOTIFICATION_ID = 0x5452414E

    /**
     * The foreground notification of the translation service. A chapter in a queue says which one
     * it is, so a batch reads as one job; the page progress inside the chapter stays visible.
     */
    fun build(
        context: Context,
        done: Int,
        total: Int,
        chapterIndex: Int = 0,
        chapterCount: Int = 0,
        queueBase: Int = 0,
        queueTotal: Int = 0,
    ): android.app.Notification {
        ensureChannel(context)
        val builder = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_translate)
            .setContentTitle(context.getString(R.string.translate_chapter))
            .setContentText(statusText(done, total, chapterIndex, chapterCount))
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setContentIntent(openApp(context))
        // The bar is the whole queue: a batch reads as one job, the text keeps the chapter's own
        // page progress.
        val barTotal = if (queueTotal > 0) queueTotal else total
        if (barTotal > 0) {
            val barDone = if (queueTotal > 0) (queueBase + done).coerceIn(0, barTotal) else done
            builder.setProgress(barTotal, barDone, false)
        } else {
            builder.setProgress(0, 0, true)
        }
        return builder.build()
    }

    private fun statusText(done: Int, total: Int, chapterIndex: Int, chapterCount: Int): String {
        val pages = if (total > 0) "$done / $total" else "…"
        if (chapterCount <= 1 || chapterIndex <= 0) return pages
        return "الفصل $chapterIndex من $chapterCount · $pages"
    }

    fun progress(
        context: Context,
        done: Int,
        total: Int,
        chapterIndex: Int = 0,
        chapterCount: Int = 0,
        queueBase: Int = 0,
        queueTotal: Int = 0,
    ) {
        if (total <= 0) return
        ensureChannel(context)
        if (!context.checkNotificationPermission(CHANNEL_ID)) return
        runCatching {
            NotificationManagerCompat.from(context).notify(
                NOTIFICATION_ID,
                build(context, done, total, chapterIndex, chapterCount, queueBase, queueTotal),
            )
        }
    }

    fun finished(context: Context, done: Int, total: Int) {
        ensureChannel(context)
        if (!context.checkNotificationPermission(CHANNEL_ID)) return
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_translate)
            .setContentTitle(context.getString(R.string.translate_chapter))
            .setContentText("$done / $total")
            .setOnlyAlertOnce(true)
            .setAutoCancel(true)
            .setOngoing(false)
            .setTimeoutAfter(6000L)
            .setContentIntent(openApp(context))
            .build()
        runCatching { NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification) }
    }

    fun cancel(context: Context) {
        runCatching { NotificationManagerCompat.from(context).cancel(NOTIFICATION_ID) }
    }

    private fun openApp(context: Context): PendingIntent? {
        val intent = context.packageManager.getLaunchIntentForPackage(context.packageName) ?: return null
        // No CLEAR_TOP: a tap brings the app back as it was, with the chapter list still on top.
        // Clearing it finished the details screen, and with it the loader the queue was using.
        intent.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
        return runCatching {
            PendingIntentCompat.getActivity(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT, false)
        }.getOrNull()
    }

    private fun ensureChannel(context: Context) {
        val channel = NotificationChannelCompat.Builder(CHANNEL_ID, NotificationManagerCompat.IMPORTANCE_LOW)
            .setName("Chapter translation")
            .setDescription("Progress while a chapter is translated")
            .build()
        runCatching { NotificationManagerCompat.from(context).createNotificationChannel(channel) }
    }
}
