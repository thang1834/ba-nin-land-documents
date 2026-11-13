package com.stephhoang.smartdoc.media

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import com.stephhoang.smartdoc.core.SerialScan
import java.util.concurrent.TimeUnit

/**
 * Đọc số seri trên trang bìa GCN bằng ML Kit Text Recognition (mô hình đóng gói trong app, chạy offline), mười biến thể ảnh
 * như `SerialReader.swift`; quy tắc gộp phiếu / tự đặt tên nằm ở [SerialScan]. Gọi trên luồng nền.
 */
object SerialOcr {
    const val MAX_SIDE = 2400
    private val recognizer by lazy { TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS) }

    fun read(cover: Bitmap): SerialScan.Reading {
        val img = Images.fit(cover, MAX_SIDE)
        val red by lazy { Images.redChannel(img) }
        val rotated = HashMap<Pair<Boolean, Int>, Bitmap>()
        fun source(useRed: Boolean, rotation: Int) = rotated.getOrPut(useRed to rotation) { Images.rotate(if (useRed) red else img, rotation) }
        val passes = SerialScan.variants.map { v ->
            val page = source(v.red, v.rotation)
            SerialScan.Pass(v, runCatching { recognize(page, v.region) }.getOrNull())
        }
        return SerialScan.combine(passes, portraitUpright = { r ->
            val sideways = r == 90 || r == 270
            if (sideways) img.width > img.height else img.height > img.width
        })
    }

    /** Đọc một trang (đã xoay theo chiều đọc), chỉ vùng `region` nếu có; tọa độ dòng trả về theo cả trang, 0…1, gốc trên trái. */
    private fun recognize(page: Bitmap, region: SerialScan.Box?): List<SerialScan.Line> {
        val x0 = ((region?.left ?: 0f) * page.width).toInt()
        val y0 = ((region?.top ?: 0f) * page.height).toInt()
        val x1 = ((region?.right ?: 1f) * page.width).toInt().coerceAtMost(page.width)
        val y1 = ((region?.bottom ?: 1f) * page.height).toInt().coerceAtMost(page.height)
        val part = if (region == null) page else Bitmap.createBitmap(page, x0, y0, x1 - x0, y1 - y0)
        val text = Tasks.await(recognizer.process(InputImage.fromBitmap(part, 0)), 30, TimeUnit.SECONDS)
        val w = page.width.toFloat(); val h = page.height.toFloat()
        return text.textBlocks.flatMap { it.lines }.map { line ->
            val b = line.boundingBox
            val box = if (b == null) SerialScan.Box(0f, 0f, 0f, 0f) else
                SerialScan.Box((x0 + b.left) / w, (y0 + b.top) / h, (x0 + b.right) / w, (y0 + b.bottom) / h)
            SerialScan.Line(line.text, box, line.confidence)
        }
    }
}
