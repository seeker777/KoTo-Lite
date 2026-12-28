package org.skepsun.kototoro.reader.mangatranslate

import android.net.Uri

sealed interface TranslateState {
    object Idle : TranslateState
    object Skipped : TranslateState
    object Loading : TranslateState
    data class Done(val blocks: List<TranslateBlock>, val imageUri: Uri) : TranslateState
    data class Failed(val message: String) : TranslateState
}
