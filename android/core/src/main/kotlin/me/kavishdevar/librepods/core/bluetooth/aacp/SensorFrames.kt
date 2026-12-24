package me.kavishdevar.librepods.core.bluetooth.aacp

/** Reassemble bounded RTBuddy frames before handing their payloads to generated protobuf types. */
internal class SensorFrames {
    private var carry = byteArrayOf()
    private var generation = 0L

    fun feed(chunk: ByteArray, catalogGeneration: Long = 0L): List<ByteArray> {
        // A primary swap can leave the AACP socket open mid-frame.
        if (generation != catalogGeneration) {
            carry = byteArrayOf()
            generation = catalogGeneration
        }
        if (carry.size + chunk.size > MAX_FRAME_BYTES * 2) {
            carry = byteArrayOf()
            return emptyList()
        }
        val input = carry + chunk
        val frames = mutableListOf<ByteArray>()
        var cursor = 0
        while (input.size - cursor >= PREFIX.size) {
            if (!PREFIX.indices.all { input[cursor + it] == PREFIX[it] }) { cursor++; continue }
            if (input.size - cursor < 12) break
            val length = (input[cursor + 10].toInt() and 255) or ((input[cursor + 11].toInt() and 255) shl 8)
            val descriptor = input.copyOfRange(cursor + 6, cursor + 10)
            val remote = descriptor.contentEquals(byteArrayOf(0, 8, 0, 0))
            if (length > if (remote) 4096 else MAX_WX_BYTES) { cursor += PREFIX.size; continue }
            val end = cursor + 12 + length
            if (end > input.size) break
            if (remote || descriptor.contentEquals(byteArrayOf(0, 0, 0x10, 0))) {
                frames += input.copyOfRange(cursor, end)
            }
            cursor = end
        }
        carry = input.copyOfRange(cursor, input.size)
        return frames
    }
    companion object {
        private const val MAX_WX_BYTES = 16_384
        private const val MAX_FRAME_BYTES = 12 + MAX_WX_BYTES
        private val PREFIX = byteArrayOf(4, 0, 4, 0, 0x17, 0)
    }
}
