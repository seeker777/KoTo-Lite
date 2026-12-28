package org.skepsun.kototoro.reader.mangatranslate

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.widget.Toast

/**
 * One line under the chapter list when a run ends, so a tap always answers back even when the
 * whole chapter was already translated and there was nothing left to do.
 */
object TranslateNotice {

    private val main = Handler(Looper.getMainLooper())

    fun show(context: Context, text: String) {
        val app = context.applicationContext
        main.post { runCatching { Toast.makeText(app, text, Toast.LENGTH_SHORT).show() } }
    }
}
