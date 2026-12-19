#!/usr/bin/env python3
"""KoTo Lite r70: one utterance across two bubbles, and no source line drawn as Arabic.

Ahmed's 2026-12-19 report, two screenshots:

1. One Korean sentence the artist split across two adjacent bubbles came back
   as two independent Arabic sentences. Cause: r64 changed the fast engine from
   one numbered block per page to one `q` per bubble (correct for keeping
   bubbles from bleeding into each other), so nothing ever sees the two halves
   as one sentence. Fix: before the request, join exactly the bubbles that read
   as one utterance, send the joined text as one `q`, then split the answer back
   across the same bubbles at a sentence boundary.

2. One line of a caption box stayed in Korean while the lines above and below
   were Arabic. Cause: an answer that is not Arabic is passed through
   guardOutput unchanged, and a block with no answer is dropped, so the
   original lettering is what the reader sees. Fix: an answer that still
   carries Hangul, or that is the source unchanged, counts as a bad answer and
   is retried; if it is still not Arabic it is dropped instead of drawn, and
   the count is recorded.

Neither change touches the cache format, the settings keys or the store
version: joined text is simply a new key in the same session cache.
"""
import pathlib
import sys

root = pathlib.Path.cwd()
ENGINE = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/PageTranslationEngine.kt'
NEW = 'app/src/main/kotlin/org/skepsun/kototoro/reader/mangatranslate/UtteranceJoin.kt'


def die(message):
    print('r70: ' + message)
    sys.exit(1)


def read(path):
    return (root / path).read_text(encoding='utf-8')


def write(path, text):
    (root / path).write_text(text, encoding='utf-8')


def rep(path, old, new, count=1):
    text = read(path)
    found = text.count(old)
    if found != count:
        die('%s: expected %d occurrence(s) of %r, found %d' % (path, count, old[:80], found))
    write(path, text.replace(old, new))


def need(path, fragment):
    if fragment not in read(path):
        die('%s: missing %r' % (path, fragment))


UTTERANCE_JOIN = '''package org.skepsun.kototoro.reader.mangatranslate

import java.text.Normalizer

/**
 * Two bubbles that carry one utterance are translated as one sentence.
 *
 * r64 sends one bubble per request so bubbles cannot bleed into each other,
 * which also means a sentence the artist split across two adjacent bubbles is
 * translated twice, each half as a sentence of its own. This joins exactly the
 * pairs that read as one utterance, sends them as one text, and splits the
 * answer back across the same bubbles.
 *
 * The join is deliberately narrow. Both boxes must be short (one or two lines,
 * never a narration box), they must share a line of sight, nothing may sit
 * between them, and the earlier bubble (the right one, in reading order) must
 * not end a sentence. Two unrelated bubbles almost always end their sentence,
 * so they stay apart.
 */
object UtteranceJoin {

    /** A run of bubbles that is one utterance: [members] index the page's blocks. */
    class Run(val members: List<Int>, val text: String)

    private const val MAX_LINES = 2.6f
    private const val MIN_BAND_OVERLAP = 0.6f
    private const val MAX_JOINED_CHARS = 320

    /** A sentence that has ended. A tilde does not end one: it invites the next bubble. */
    private val TERMINAL = charArrayOf('.', '!', '?', '\\u061F', '\\u2026', '\\u3002', '\\uFF01', '\\uFF1F')

    /** Where an answer may be cut when it is split back across the bubbles. */
    private val CUTS = charArrayOf('.', '!', '?', '\\u061F', '\\u2026', '\\u060C', '\\u3002', '\\uFF01', '\\uFF1F', '\\uFE50')

    fun runs(blocks: List<TranslateBlock>): List<Run> {
        if (blocks.size < 2) return emptyList()
        // Reading order right to left, then top to bottom.
        val order = blocks.indices.sortedWith(
            compareByDescending<Int> { blocks[it].right }.thenBy { blocks[it].top },
        )
        val used = BooleanArray(blocks.size)
        val found = ArrayList<Run>()
        for (slot in order.indices) {
            val start = order[slot]
            if (used[start]) continue
            val chain = ArrayList<Int>()
            chain.add(start)
            var current = start
            while (true) {
                val next = order.drop(slot + 1).firstOrNull { candidate ->
                    !used[candidate] &&
                        oneUtterance(blocks, blocks[current], blocks[candidate], chain) &&
                        !endsSentence(blocks[current].original)
                } ?: break
                chain.add(next)
                used[next] = true
                current = next
            }
            if (chain.size < 2) {
                used[start] = false
                continue
            }
            val text = chain.joinToString(" ") { blocks[it].original.trim() }.trim()
            if (text.length > MAX_JOINED_CHARS) {
                for (member in chain) used[member] = false
                continue
            }
            for (member in chain) used[member] = true
            found.add(Run(chain, text))
        }
        return found
    }

    /** True when [left] sits after [right] on the same line of sight, as one utterance would. */
    private fun oneUtterance(
        blocks: List<TranslateBlock>,
        right: TranslateBlock,
        left: TranslateBlock,
        chain: List<Int>,
    ): Boolean {
        if (right.height <= 0f || left.height <= 0f) return false
        if (lines(right) > MAX_LINES || lines(left) > MAX_LINES) return false
        if (left.right > right.left + 1e-4f) return false
        val overlap = minOf(right.bottom, left.bottom) - maxOf(right.top, left.top)
        if (overlap <= 0f) return false
        if (overlap / minOf(right.height, left.height) < MIN_BAND_OVERLAP) return false
        // Nothing may sit between the two: a third bubble in the gap means these
        // two are not neighbours.
        val between = blocks.indices.any { index ->
            if (index in chain || blocks[index] === left || blocks[index] === right) return@any false
            val other = blocks[index]
            val inGap = other.right > left.right + 1e-4f && other.left < right.left - 1e-4f
            val shared = minOf(right.bottom, other.bottom) - maxOf(right.top, other.top)
            inGap && shared > 0f
        }
        return !between
    }

    private fun lines(block: TranslateBlock): Float =
        if (block.lineHeight > 0f) block.height / block.lineHeight else 1f

    private fun endsSentence(text: String): Boolean {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return true
        return trimmed.last() in TERMINAL
    }

    /**
     * Splits one answer back across the bubbles it came from, in reading order,
     * by the share of the source each bubble carried, and only ever at a
     * sentence or clause boundary near that share.
     */
    fun split(answer: String, sources: List<String>): List<String> {
        if (sources.size < 2) return listOf(answer)
        var rest = answer.trim()
        val parts = ArrayList<String>(sources.size)
        var remaining = sources.sumOf { it.trim().length }.coerceAtLeast(1)
        for ((index, source) in sources.withIndex()) {
            val share = source.trim().length.coerceAtLeast(1)
            if (index == sources.lastIndex || rest.isEmpty()) {
                parts.add(rest.trim())
                rest = ""
                continue
            }
            val target = (rest.length.toLong() * share / remaining.coerceAtLeast(1)).toInt()
            val cut = cutNear(rest, target)
            parts.add(rest.substring(0, cut).trim())
            rest = rest.substring(cut).trim()
            remaining -= share
        }
        while (parts.size < sources.size) parts.add("")
        return parts
    }

    private fun cutNear(text: String, target: Int): Int {
        if (text.length < 2) return text.length
        val wanted = target.coerceIn(1, text.length - 1)
        val window = maxOf(4, text.length / 4)
        var best = -1
        var bestDistance = Int.MAX_VALUE
        for (index in 0 until text.length) {
            val ch = text[index]
            val isCut = ch in CUTS || ch == ' '
            if (!isCut) continue
            val distance = kotlin.math.abs(index + 1 - wanted)
            if (distance < bestDistance && distance <= window) {
                best = index + 1
                bestDistance = distance
            }
        }
        if (best <= 0) return wanted
        return best.coerceIn(1, text.length - 1)
    }

    /** An answer that is still not Arabic: Hangul or CJK left in a translation. */
    fun isForeignAnswer(source: String, answer: String): Boolean {
        if (answer.isBlank()) return false
        if (answer.trim() == source.trim()) return true
        return answer.any { ch ->
            ch in '\\uAC00'..'\\uD7A3' ||   // Hangul syllables
                ch in '\\u1100'..'\\u11FF' || // Hangul jamo
                ch in '\\u3130'..'\\u318F' || // Hangul compatibility jamo
                ch in '\\u4E00'..'\\u9FFF'    // CJK ideographs
        }
    }

    /** Arabic presentation forms back to the letters that carry the same word. */
    fun normalizeArabic(text: String): String {
        if (text.isEmpty()) return text
        val hasForms = text.any { it in '\\uFB50'..'\\uFDFF' || it in '\\uFE70'..'\\uFEFF' }
        if (!hasForms) return text
        return runCatching { Normalizer.normalize(text, Normalizer.Form.NFKC) }.getOrDefault(text)
    }
}
'''


def main():
    need(ENGINE, 'val texts = unique.map { it.original.trim() }.distinct()')
    need(ENGINE, 'val answers = translateAll(texts.map { sendText(it) }, source, target)')
    need(ENGINE, 'TranslateTextCleanup.guardOutput(block.original, raw)')
    need(ENGINE, 'if (answer.isNullOrBlank()) return true')

    write(NEW, UTTERANCE_JOIN)

    # 1. the runs, and every text the page will actually send (single bubbles + joined runs)
    rep(
        ENGINE,
        '        val texts = unique.map { it.original.trim() }.distinct()\n',
        '        val texts = unique.map { it.original.trim() }.distinct()\n'
        '        // r70: bubbles that carry one utterance travel as one text, and the\n'
        '        // answer is split back across them below.\n'
        '        val utteranceRuns = UtteranceJoin.runs(unique)\n'
        '        val joinedTexts = utteranceRuns.map { it.text }.filter { it.isNotBlank() }\n'
        '        val allTexts = (texts + joinedTexts).distinct()\n',
    )

    # 2. names are protected across every text, joined runs included
    rep(
        ENGINE,
        '        val repeatedNames = TranslateTextCleanup.repeatedNameCandidates(texts)',
        '        val repeatedNames = TranslateTextCleanup.repeatedNameCandidates(allTexts)',
    )
    rep(
        ENGINE,
        '        val protectedNames = texts.associateWith {',
        '        val protectedNames = allTexts.associateWith {',
    )

    # 3. send the joined runs too
    rep(
        ENGINE,
        '        val answers = translateAll(texts.map { sendText(it) }, source, target)',
        '        val answers = translateAll(allTexts.map { sendText(it) }, source, target)',
    )

    # 4. map every answer back, then split the joined ones across their bubbles
    rep(
        ENGINE,
        '        for (text in texts) {\n'
        '            answers[sendText(text)]?.let { translations[text] = restore(text, it) }\n'
        '        }\n',
        '        for (text in allTexts) {\n'
        '            answers[sendText(text)]?.let { translations[text] = restore(text, it) }\n'
        '        }\n'
        '        for (run in utteranceRuns) {\n'
        '            val answer = translations[run.text].orEmpty()\n'
        '            if (answer.isBlank()) continue\n'
        '            val parts = UtteranceJoin.split(answer, run.members.map { unique[it].original })\n'
        '            for ((slot, member) in run.members.withIndex()) {\n'
        '                val part = parts.getOrNull(slot).orEmpty()\n'
        '                if (part.isNotBlank()) {\n'
        '                    translations[unique[member].original.trim()] = part\n'
        '                }\n'
        '            }\n'
        '        }\n',
    )

    # 5. a line that is still the source, or not Arabic at all, is never drawn as a translation
    rep(
        ENGINE,
        '            val translated = TranslateTextCleanup.guardOutput(block.original, raw)\n'
        '            if (translated.isBlank()) null else block.copy(translated = translated)',
        '            val guarded = TranslateTextCleanup.guardOutput(block.original, raw)\n'
        '            val translated = UtteranceJoin.normalizeArabic(guarded)\n'
        '            if (translated.isBlank() || UtteranceJoin.isForeignAnswer(block.original, translated)) {\n'
        '                null\n'
        '            } else {\n'
        '                block.copy(translated = translated)\n'
        '            }',
    )

    # 6. and it counts as a bad answer first, so it gets one fresh retry
    rep(
        ENGINE,
        '        if (answer.isNullOrBlank()) return true\n',
        '        if (answer.isNullOrBlank()) return true\n'
        '        if (UtteranceJoin.isForeignAnswer(text, answer)) return true\n',
    )

    print('r70: utterance join across adjacent bubbles, no source line drawn as Arabic')


main()
