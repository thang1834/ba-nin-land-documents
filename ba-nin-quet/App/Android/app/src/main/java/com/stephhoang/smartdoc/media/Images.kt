package com.stephhoang.smartdoc.media

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RectF
import androidx.exifinterface.media.ExifInterface
import com.stephhoang.smartdoc.core.image.Pt
import com.stephhoang.smartdoc.core.image.Rgb
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import kotlin.math.max

/** Đọc / ghi / nắn ảnh trên Android. */
object Images {
    /** Giải mã JPEG, xoay theo EXIF, thu nhỏ (theo lũy thừa 2 rồi chính xác) cho cạnh dài ≤ `maxSide`. */
    fun decode(bytes: ByteArray, maxSide: Int): Bitmap? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        if (bounds.outWidth <= 0) return null
        var sample = 1
        while (max(bounds.outWidth, bounds.outHeight) / (sample * 2) >= maxSide) sample *= 2
        val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample }) ?: return null
        val degrees = runCatching { ExifInterface(ByteArrayInputStream(bytes)).rotationDegrees }.getOrDefault(0)
        return fit(rotate(bmp, degrees), maxSide)
    }

    fun decodeFile(file: File, maxSide: Int): Bitmap? = runCatching { decode(file.readBytes(), maxSide) }.getOrNull()

    fun fit(bmp: Bitmap, maxSide: Int): Bitmap {
        val side = max(bmp.width, bmp.height)
        if (side <= maxSide) return bmp
        val k = maxSide.toFloat() / side
        return Bitmap.createScaledBitmap(bmp, max(1, (bmp.width * k).toInt()), max(1, (bmp.height * k).toInt()), true)
    }

    fun rotate(bmp: Bitmap, degrees: Int): Bitmap {
        if (degrees % 360 == 0) return bmp
        val m = Matrix().apply { postRotate(degrees.toFloat()) }
        return Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true)
    }

    fun jpeg(bmp: Bitmap, quality: Int): ByteArray =
        ByteArrayOutputStream().also { bmp.compress(Bitmap.CompressFormat.JPEG, quality, it) }.toByteArray()

    fun toRgb(bmp: Bitmap): Rgb {
        val px = IntArray(bmp.width * bmp.height)
        val src = if (bmp.config == Bitmap.Config.ARGB_8888) bmp else bmp.copy(Bitmap.Config.ARGB_8888, false)
        src.getPixels(px, 0, bmp.width, 0, 0, bmp.width, bmp.height)
        return Rgb(bmp.width, bmp.height, px)
    }

    fun fromRgb(img: Rgb): Bitmap = Bitmap.createBitmap(img.argb, img.width, img.height, Bitmap.Config.ARGB_8888)

    /** Nắn phối cảnh tứ giác `q` (trên-trái → dưới-trái, tọa độ của `src`) về ảnh `w × h`. */
    fun warp(src: Bitmap, q: List<Pt>, w: Int, h: Int): Bitmap {
        val from = floatArrayOf(q[0].x.toFloat(), q[0].y.toFloat(), q[1].x.toFloat(), q[1].y.toFloat(),
            q[2].x.toFloat(), q[2].y.toFloat(), q[3].x.toFloat(), q[3].y.toFloat())
        val to = floatArrayOf(0f, 0f, w.toFloat(), 0f, w.toFloat(), h.toFloat(), 0f, h.toFloat())
        val m = Matrix().apply { setPolyToPoly(from, 0, to, 0, 4) }
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        Canvas(out).apply {
            drawColor(Color.WHITE)
            drawBitmap(src, m, Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG))
        }
        return out
    }

    /** Tô trắng phần ngoài bốn góc bo của thẻ ID-1 (bán kính 3,18 mm), như `_bo_goc` của Bá Nin. */
    fun roundCardCorners(card: Bitmap): Bitmap {
        val out = card.copy(Bitmap.Config.ARGB_8888, true)
        val r = 3.18f / 85.6f * max(card.width, card.height)
        val c = Canvas(out)
        val outside = Path().apply {
            fillType = Path.FillType.EVEN_ODD
            addRect(0f, 0f, card.width.toFloat(), card.height.toFloat(), Path.Direction.CW)
            addRoundRect(RectF(0f, 0f, card.width.toFloat(), card.height.toFloat()), r, r, Path.Direction.CW)
        }
        c.drawPath(outside, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; xfermode = PorterDuffXfermode(PorterDuff.Mode.SRC) })
        return out
    }

    /** Kênh đỏ chép sang cả ba kênh: chữ tối trên bìa đỏ thành chữ tối trên nền sáng (đọc seri). */
    fun redChannel(bmp: Bitmap): Bitmap {
        val px = IntArray(bmp.width * bmp.height)
        bmp.getPixels(px, 0, bmp.width, 0, 0, bmp.width, bmp.height)
        for (i in px.indices) { val r = (px[i] shr 16) and 0xFF; px[i] = (0xFF shl 24) or (r shl 16) or (r shl 8) or r }
        return Bitmap.createBitmap(px, bmp.width, bmp.height, Bitmap.Config.ARGB_8888)
    }
}
