package com.stephhoang.smartdoc.core

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * Ghi JSON theo cách `JSONEncoder` của Swift với `[.sortedKeys]` (gọn) hoặc `[.prettyPrinted, .sortedKeys]` (manifest):
 * khóa xếp theo thứ tự, `"khóa" : giá trị`, thụt 2 dấu cách, `/` ghi thành `\/`, chữ có dấu giữ nguyên UTF-8.
 */
object SwiftJson {
    fun encode(element: JsonElement, pretty: Boolean): String = StringBuilder().also { write(it, element, pretty, 0) }.toString()

    private fun write(out: StringBuilder, e: JsonElement, pretty: Boolean, depth: Int) {
        when (e) {
            is JsonNull -> out.append("null")
            is JsonPrimitive -> if (e.isString) writeString(out, e.content) else out.append(e.content)
            is JsonArray -> {
                if (e.isEmpty()) { out.append("[]"); return }
                out.append('[')
                e.forEachIndexed { i, item ->
                    if (i > 0) out.append(',')
                    if (pretty) out.append('\n').append(indent(depth + 1))
                    write(out, item, pretty, depth + 1)
                }
                if (pretty) out.append('\n').append(indent(depth))
                out.append(']')
            }
            is JsonObject -> {
                val keys = e.keys.sorted()
                if (keys.isEmpty()) { out.append("{}"); return }
                out.append('{')
                keys.forEachIndexed { i, key ->
                    if (i > 0) out.append(',')
                    if (pretty) out.append('\n').append(indent(depth + 1))
                    writeString(out, key)
                    out.append(if (pretty) " : " else ":")
                    write(out, e.getValue(key), pretty, depth + 1)
                }
                if (pretty) out.append('\n').append(indent(depth))
                out.append('}')
            }
        }
    }

    private fun indent(depth: Int) = "  ".repeat(depth)

    private fun writeString(out: StringBuilder, s: String) {
        out.append('"')
        for (c in s) {
            when (c) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '/' -> out.append("\\/")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                else -> if (c < ' ') out.append("\\u%04x".format(c.code)) else out.append(c)
            }
        }
        out.append('"')
    }
}
