package org.skepsun.kototoro.reader.mangatranslate

import java.io.ByteArrayOutputStream

/**
 * Just enough protobuf to talk to the Google Lens upload API: the request the Chromium overlay
 * sends and the text layout that comes back. Field numbers match the public lens overlay schema.
 */
internal class ProtoWriter {

    private val out = ByteArrayOutputStream()

    private fun varint(value: Long) {
        var v = value
        while (true) {
            val b = (v and 0x7F).toInt()
            v = v ushr 7
            if (v == 0L) {
                out.write(b)
                return
            }
            out.write(b or 0x80)
        }
    }

    private fun tag(field: Int, wire: Int) {
        varint(((field shl 3) or wire).toLong())
    }

    fun fieldVarint(field: Int, value: Long) {
        tag(field, 0)
        varint(value)
    }

    fun fieldBytes(field: Int, value: ByteArray) {
        tag(field, 2)
        varint(value.size.toLong())
        out.write(value)
    }

    fun fieldString(field: Int, value: String) = fieldBytes(field, value.toByteArray(Charsets.UTF_8))

    fun fieldMessage(field: Int, value: ByteArray) = fieldBytes(field, value)

    fun toByteArray(): ByteArray = out.toByteArray()
}

internal class ProtoField(val wire: Int, val value: Long, val bytes: ByteArray)

internal class ProtoNode(private val fields: Map<Int, List<ProtoField>>) {

    fun message(field: Int): ProtoNode? =
        fields[field]?.firstOrNull { it.wire == 2 }?.bytes?.let { parse(it) }

    fun messages(field: Int): List<ProtoNode> =
        fields[field].orEmpty().filter { it.wire == 2 }.mapNotNull { parse(it.bytes) }

    fun string(field: Int): String =
        fields[field]?.firstOrNull { it.wire == 2 }?.bytes?.toString(Charsets.UTF_8).orEmpty()

    fun int(field: Int): Int =
        fields[field]?.firstOrNull { it.wire == 0 }?.value?.toInt() ?: 0

    fun float(field: Int): Float {
        val bytes = fields[field]?.firstOrNull { it.wire == 5 }?.bytes ?: return 0f
        if (bytes.size < 4) return 0f
        var bits = 0
        for (i in 3 downTo 0) {
            bits = (bits shl 8) or (bytes[i].toInt() and 0xFF)
        }
        return Float.fromBits(bits)
    }

    companion object {

        fun parse(data: ByteArray): ProtoNode? {
            val fields = HashMap<Int, MutableList<ProtoField>>()
            var i = 0
            try {
                while (i < data.size) {
                    val key = readVarint(data, i)
                    i = key.second
                    val field = (key.first ushr 3).toInt()
                    if (field <= 0) return null
                    when (key.first.toInt() and 7) {
                        0 -> {
                            val v = readVarint(data, i)
                            i = v.second
                            fields.getOrPut(field) { ArrayList() }.add(ProtoField(0, v.first, ByteArray(0)))
                        }
                        1 -> {
                            if (i + 8 > data.size) return null
                            fields.getOrPut(field) { ArrayList() }.add(ProtoField(1, 0, data.copyOfRange(i, i + 8)))
                            i += 8
                        }
                        2 -> {
                            val len = readVarint(data, i)
                            i = len.second
                            val size = len.first.toInt()
                            if (size < 0 || i + size > data.size) return null
                            fields.getOrPut(field) { ArrayList() }
                                .add(ProtoField(2, 0, data.copyOfRange(i, i + size)))
                            i += size
                        }
                        5 -> {
                            if (i + 4 > data.size) return null
                            fields.getOrPut(field) { ArrayList() }.add(ProtoField(5, 0, data.copyOfRange(i, i + 4)))
                            i += 4
                        }
                        else -> return null
                    }
                }
            } catch (e: Exception) {
                return null
            }
            return ProtoNode(fields)
        }

        private fun readVarint(data: ByteArray, start: Int): Pair<Long, Int> {
            var shift = 0
            var value = 0L
            var i = start
            while (true) {
                if (i >= data.size || shift > 63) throw IllegalArgumentException("bad varint")
                val b = data[i].toInt()
                i++
                value = value or ((b and 0x7F).toLong() shl shift)
                if (b and 0x80 == 0) return value to i
                shift += 7
            }
        }
    }
}
