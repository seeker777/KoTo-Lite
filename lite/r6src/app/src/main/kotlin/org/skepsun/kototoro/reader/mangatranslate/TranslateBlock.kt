package org.skepsun.kototoro.reader.mangatranslate

/** One translated bubble. Coordinates are normalised to the page (0..1 on each axis). */
data class TranslateBlock(
    val original: String,
    val translated: String,
    val left: Float,
    val top: Float,
    val right: Float,
    val bottom: Float,
) {
    val width: Float get() = right - left
    val height: Float get() = bottom - top
}
