package com.stephhoang.smartdoc.core.docx

import org.w3c.dom.Document
import org.w3c.dom.Element
import org.w3c.dom.Node
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream
import javax.xml.parsers.DocumentBuilderFactory
import javax.xml.transform.OutputKeys
import javax.xml.transform.TransformerFactory
import javax.xml.transform.dom.DOMSource
import javax.xml.transform.stream.StreamResult

/** Không gian tên của WordprocessingML và phần ảnh. */
object Ns {
    const val W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    const val WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    const val A = "http://schemas.openxmlformats.org/drawingml/2006/main"
    const val PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
    const val R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    const val IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
    const val PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
    const val TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
}

/**
 * Gói .docx trong bộ nhớ: các phần theo tên, và cây XML của những phần đã mở để sửa (`word/document.xml`,
 * quan hệ, kiểu file). Bộ dựng PDF đọc thẳng từ gói này, không cần ghi ra file Word rồi đọc lại.
 */
class DocxPackage(private val parts: LinkedHashMap<String, ByteArray>) {
    private val trees = HashMap<String, Document>()

    val names: Set<String> get() = parts.keys

    operator fun get(name: String): ByteArray? = trees[name]?.let(::serialize) ?: parts[name]

    operator fun set(name: String, data: ByteArray) { trees.remove(name); parts[name] = data }

    /** Cây XML của một phần (mở một lần, sửa tại chỗ). Null khi không có hay XML hỏng. */
    fun xml(name: String): Document? = trees[name] ?: parts[name]?.let { parse(it) }?.also { trees[name] = it }

    /** Gói Word hoàn chỉnh (ZIP). */
    fun toDocx(): ByteArray {
        val out = ByteArrayOutputStream()
        ZipOutputStream(out).use { z ->
            for (name in parts.keys) {
                z.putNextEntry(ZipEntry(name))
                z.write(this[name]!!)
                z.closeEntry()
            }
        }
        return out.toByteArray()
    }

    companion object {
        /** Đọc gói .docx; null khi không phải ZIP. */
        fun read(data: ByteArray): DocxPackage? = runCatching {
            val parts = LinkedHashMap<String, ByteArray>()
            ZipInputStream(ByteArrayInputStream(data)).use { z ->
                while (true) {
                    val e = z.nextEntry ?: break
                    if (!e.isDirectory) parts[e.name] = z.readBytes()
                }
            }
            if (parts.isEmpty()) null else DocxPackage(parts)
        }.getOrNull()

        fun parse(data: ByteArray): Document? = runCatching {
            val f = DocumentBuilderFactory.newInstance()
            f.isNamespaceAware = true
            f.isExpandEntityReferences = false
            runCatching { f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true) }
            f.newDocumentBuilder().parse(ByteArrayInputStream(data))
        }.getOrNull()

        fun serialize(doc: Document): ByteArray {
            val out = ByteArrayOutputStream()
            val t = TransformerFactory.newInstance().newTransformer()
            t.setOutputProperty(OutputKeys.ENCODING, "UTF-8")
            t.setOutputProperty(OutputKeys.STANDALONE, "yes")
            t.transform(DOMSource(doc), StreamResult(out))
            return out.toByteArray()
        }
    }
}

// ---- phụ trợ DOM: tên theo không gian tên W

internal fun Element.wChildren(local: String): List<Element> = children().filter { it.namespaceURI == Ns.W && it.localName == local }
internal fun Element.wChild(local: String): Element? = wChildren(local).firstOrNull()
internal fun Element.children(): List<Element> {
    val out = ArrayList<Element>()
    var n = firstChild
    while (n != null) { if (n.nodeType == Node.ELEMENT_NODE) out += n as Element; n = n.nextSibling }
    return out
}
internal fun Element.descendants(ns: String, local: String): List<Element> {
    val out = ArrayList<Element>()
    fun walk(e: Element) { for (c in e.children()) { if (c.namespaceURI == ns && c.localName == local) out += c; walk(c) } }
    walk(this)
    return out
}
internal fun Element.wAttr(local: String): String? = if (hasAttributeNS(Ns.W, local)) getAttributeNS(Ns.W, local) else null
internal fun Element.isW(local: String) = namespaceURI == Ns.W && localName == local
