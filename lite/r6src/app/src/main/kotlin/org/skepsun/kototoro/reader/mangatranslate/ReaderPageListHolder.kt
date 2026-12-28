package org.skepsun.kototoro.reader.mangatranslate

import org.skepsun.kototoro.reader.ui.pager.ReaderPage

/**
 * The page list of the chapter currently open, published by the reader so the translator can
 * preload the pages after the one being read. Plain field on purpose: it is read once per
 * request, never observed.
 */
object ReaderPageListHolder {
    @Volatile
    var pages: List<ReaderPage> = emptyList()
}
