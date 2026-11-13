package com.stephhoang.smartdoc.media

import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.Naming
import com.stephhoang.smartdoc.core.PageRecord
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.math.min

/** Dựng PDF và ZIP như `PDFComposer.swift` / `BatchExporter.swift`: A4, lề 3 mm, mỗi ảnh một trang, tên `<seri>-GCN.pdf`. */
object PdfExport {
    private const val A4_W = 595
    private const val A4_H = 842
    private const val MARGIN = 3 / 25.4f * 72

    fun writePdf(store: BatchStore, batch: Batch, pages: List<PageRecord>, out: File) {
        val doc = PdfDocument()
        try {
            pages.forEachIndexed { i, p ->
                val bmp = Images.decodeFile(store.pageFile(batch.id, p.file), 3000)?.let { Images.rotate(it, p.rotation) } ?: return@forEachIndexed
                val page = doc.startPage(PdfDocument.PageInfo.Builder(A4_W, A4_H, i + 1).create())
                val boxW = A4_W - 2 * MARGIN; val boxH = A4_H - 2 * MARGIN
                val k = min(boxW / bmp.width, boxH / bmp.height)
                val m = Matrix().apply {
                    postScale(k, k)
                    postTranslate((A4_W - bmp.width * k) / 2, (A4_H - bmp.height * k) / 2)
                }
                page.canvas.drawBitmap(bmp, m, Paint(Paint.FILTER_BITMAP_FLAG))
                doc.finishPage(page)
            }
            FileOutputStream(out).use { doc.writeTo(it) }
        } finally {
            doc.close()
        }
    }

    /** PDF của một loại giấy trong hồ sơ, tên chuẩn khi đã có seri. */
    fun casePdf(store: BatchStore, batch: Batch, c: CaseRecord, kind: DocumentKind, dir: File): File? {
        val pages = c.pages(kind).ifEmpty { return null }
        val name = c.serial?.takeIf { c.serialStatus.isNamed }?.let { Naming.fileName(it, kind) } ?: "${c.id.toString().take(8)}-${kind.raw}.pdf"
        return File(dir, name).also { writePdf(store, batch, pages, it) }
    }

    /** ZIP phẳng của cả lô (`<lô>.zip` chứa mọi `<seri>-GCN.pdf`, `<seri>-GT.pdf`). Gọi sau khi [com.stephhoang.smartdoc.core.ExportCheck] cho qua. */
    fun lotZip(store: BatchStore, batch: Batch, dir: File): File {
        dir.mkdirs()
        val tmp = File(dir, "pdf").apply { deleteRecursively(); mkdirs() }
        val zip = File(dir, "${Naming.sanitizedBatchName(batch.name)}.zip")
        ZipOutputStream(FileOutputStream(zip)).use { z ->
            for (c in batch.cases) for (kind in DocumentKind.entries) {
                val pdf = casePdf(store, batch, c, kind, tmp) ?: continue
                z.putNextEntry(ZipEntry(pdf.name))
                pdf.inputStream().use { it.copyTo(z) }
                z.closeEntry()
            }
        }
        tmp.deleteRecursively()
        return zip
    }
}
