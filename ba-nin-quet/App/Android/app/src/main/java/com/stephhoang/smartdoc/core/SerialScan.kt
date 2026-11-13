package com.stephhoang.smartdoc.core

import java.text.Normalizer

/**
 * Quy tắc đọc số seri trên trang 1 GCN, chuyển từ `SerialReader.swift` (phần không phụ thuộc Vision): tách mã trong từng dòng chữ,
 * bỏ phiếu theo biến thể ảnh, nhận trang nội dung, nhận bìa dọc, quyết định tự đặt tên hay chỉ gợi ý.
 * Bộ đọc chữ (ML Kit trên Android) chỉ cần đưa vào các lượt đọc [Pass].
 */
object SerialScan {
    /** Hình chữ nhật chuẩn hóa 0…1 trên trang theo chiều đọc, gốc **trên trái** (khác Vision gốc dưới trái). */
    data class Box(val left: Float, val top: Float, val right: Float, val bottom: Float) {
        val midY get() = (top + bottom) / 2
        val width get() = right - left
        val height get() = bottom - top
    }

    data class Line(val text: String, val box: Box, val confidence: Float)

    /**
     * Một biến thể ảnh: xoay `rotation` độ theo chiều kim đồng hồ trước khi đọc, chỉ đọc vùng `region` (nil = cả trang),
     * kênh đỏ hay ảnh thường. `lines` có tọa độ theo cả trang đã xoay.
     */
    data class Variant(val red: Boolean, val rotation: Int, val region: Box?)

    data class Pass(val variant: Variant, val lines: List<Line>?)  // lines null: bộ đọc lỗi ở biến thể này

    data class Candidate(val serial: Serial, val votes: Int, val confidence: Float)

    data class Reading(
        val status: SerialStatus,
        val serial: Serial?,
        val suggestion: Serial?,
        val candidates: List<Candidate>,
        val variantsFailed: Int,
        val isContentPage: Boolean,
        val isPortraitCover: Boolean,
    )

    /** Góc dưới phải, nơi seri thường nằm. */
    val corner = Box(0.5f, 0.6f, 1f, 1f)
    /** Chân trái của mẫu bìa dọc. */
    val foot = Box(0f, 0.75f, 0.55f, 1f)

    /** Mười biến thể như lõi Swift: up/down × (cả trang, góc), kênh đỏ up/down, nằm ngang hai phía, chân trái up/down. */
    val variants = listOf(
        Variant(false, 0, null), Variant(false, 180, null),
        Variant(false, 0, corner), Variant(false, 180, corner),
        Variant(true, 0, null), Variant(true, 180, null),
        Variant(false, 270, null), Variant(false, 90, null),
        Variant(false, 0, foot), Variant(false, 180, foot),
    )

    private val pattern = Regex("""(?<![A-ZĐ0-9])([A-ZĐ]{1,2})[ .\-:]{0,2}(\d{6,8})(?![0-9])""")
    /** Số 0 đứng đầu hay bị đọc thành chữ O khi dính liền chữ cái. */
    private val zeroAsLetter = Regex("""(?<![A-ZĐ0-9])([A-ZĐ]{2})O(\d{7})(?![0-9])""")

    /** Mã trong một dòng chữ → độ tin cậy. Mã phải sửa O→0 không bao giờ đủ để tự đặt (≤ 0,9). */
    fun serialsIn(text: String, confidence: Float): Map<Serial, Float> {
        val t = Normalizer.normalize(text.uppercase(), Normalizer.Form.NFC)
        val found = HashMap<Serial, Float>()
        for (m in pattern.findAll(t)) {
            val s = Serial.parse(m.groupValues[1] + " " + m.groupValues[2]) ?: continue
            found[s] = maxOf(found[s] ?: 0f, confidence)
        }
        for (m in zeroAsLetter.findAll(t)) {
            val s = Serial.parse(m.groupValues[1] + " 0" + m.groupValues[2]) ?: continue
            found[s] = maxOf(found[s] ?: 0f, minOf(confidence, 0.9f))
        }
        return found
    }

    // ---- trang nội dung

    val contentMarkers = listOf("thua dat", "to ban do", "dien tich", "muc dich su dung",
        "thoi han su dung", "nguon goc su dung", "so vao so", "hinh thuc su dung")
    const val MIN_MARKERS = 2

    fun normalized(text: String): String {
        val plain = text.replace('Đ', 'D').replace('đ', 'd')
        return Normalizer.normalize(plain, Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "").lowercase()
    }

    fun markers(text: String): Set<String> = normalized(text).let { p -> contentMarkers.filter { p.contains(it) }.toSet() }

    private fun isNoticeHeading(line: Line) = normalized(line.text).contains("can chu y")

    // ---- bìa dọc

    fun isTitle(line: Line) = normalized(line.text).trim().startsWith("giay chung nhan") && line.box.midY <= 0.45f

    /** Số ở chân trái, đúng dạng hai chữ tám số, không phải số vào sổ. */
    fun footSerials(lines: List<Line>): Map<Serial, Float> {
        val found = HashMap<Serial, Float>()
        for (line in lines) {
            val inFoot = line.box.left in foot.left..foot.right && line.box.midY in foot.top..foot.bottom
            if (!inFoot || isLabelledRegister(line, lines)) continue
            for ((s, c) in serialsIn(line.text, line.confidence)) {
                if (s.letters.length == 2 && s.digits.length == 8) found[s] = maxOf(found[s] ?: 0f, c)
            }
        }
        return found
    }

    private fun isLabelledRegister(line: Line, lines: List<Line>): Boolean {
        fun labels(t: String) = normalized(t).contains("vao so")
        if (labels(line.text)) return true
        val h = maxOf(line.box.height, 0.005f)
        return lines.any { o ->
            if (!labels(o.text)) return@any false
            val sameRow = kotlin.math.abs(o.box.midY - line.box.midY) < h && o.box.left < line.box.left
            val above = serialsIn(o.text, 0f).isEmpty() && o.box.bottom <= line.box.midY &&
                line.box.top - o.box.bottom < h * 1.5f && o.box.left < line.box.right && o.box.right > line.box.left
            sameRow || above
        }
    }

    // ---- quyết định

    const val MIN_VOTES = 2
    const val MIN_CONFIDENCE = 0.99f
    const val MIN_LETTERS_FOR_AUTO = 2

    fun ranked(c: List<Candidate>) = c.sortedWith(compareByDescending<Candidate> { it.votes }.thenByDescending { it.confidence })

    /** Chỉ tự đặt khi có đúng một ứng viên, đủ phiếu, tin cậy tối đa, tiền tố hai chữ, không biến thể nào lỗi. */
    fun decide(candidates: List<Candidate>, complete: Boolean = true, contentPage: Boolean = false): Triple<SerialStatus, Serial?, Serial?> {
        if (contentPage) return Triple(SerialStatus.MISSING, null, null)
        val r = ranked(candidates)
        val top = r.firstOrNull() ?: return Triple(SerialStatus.MISSING, null, null)
        if (complete && r.size == 1 && top.serial.letters.length >= MIN_LETTERS_FOR_AUTO &&
            top.votes >= MIN_VOTES && top.confidence >= MIN_CONFIDENCE) {
            return Triple(SerialStatus.AUTO, top.serial, null)
        }
        return Triple(SerialStatus.SUGGESTED, null, top.serial)
    }

    /**
     * Gộp mọi lượt đọc thành kết quả. `qrOnTop(rotation)` cho biết có QR ở phần trên trang theo chiều đọc đó (bìa dọc);
     * `portraitUpright(rotation)` cho biết trang theo chiều đọc đó là khổ dọc.
     */
    fun combine(passes: List<Pass>, qrOnTop: (Int) -> Boolean = { false }, portraitUpright: (Int) -> Boolean = { true }): Reading {
        val votes = HashMap<Serial, Int>()
        val conf = HashMap<Serial, Float>()
        var failed = 0
        var titled: Int? = null
        val feet = HashMap<Int, HashMap<Serial, Pair<Int, Float>>>()
        val ok = passes.filter { it.lines != null }
        failed += passes.size - ok.size
        // Vùng lời dặn "… cần chú ý" (trang sau của sổ cũ): chữ trong đó không tính là dấu hiệu trang nội dung.
        val noticeTops = HashMap<Int, List<Box>>()
        for (p in ok) {
            val zones = p.lines!!.filter(::isNoticeHeading).map {
                val pad = it.box.width * 0.1f
                Box(it.box.left - pad, it.box.midY, it.box.right + pad, 1f)
            }
            if (zones.isNotEmpty()) noticeTops[p.variant.rotation] = (noticeTops[p.variant.rotation] ?: emptyList()) + zones
        }
        val markers = HashSet<String>()
        for (p in ok) {
            val lines = p.lines!!
            val inLine = HashMap<Serial, Float>()
            for (l in lines) for ((s, c) in serialsIn(l.text, l.confidence)) inLine[s] = maxOf(inLine[s] ?: 0f, c)
            for ((s, c) in inLine) {
                votes[s] = (votes[s] ?: 0) + 1
                conf[s] = maxOf(conf[s] ?: 0f, c)
            }
            if (p.variant.region == null && titled == null && lines.any(::isTitle)) titled = p.variant.rotation
            for ((s, c) in footSerials(lines)) {
                val m = feet.getOrPut(p.variant.rotation) { HashMap() }
                val old = m[s] ?: (0 to 0f)
                m[s] = (old.first + 1) to maxOf(old.second, c)
            }
            val zones = noticeTops[p.variant.rotation] ?: emptyList()
            val kept = lines.filter { l -> zones.none { z -> (l.box.left + l.box.right) / 2 in z.left..z.right && l.box.midY in z.top..z.bottom } }
            markers += markers(kept.joinToString(" ") { it.text })
        }
        val list = ranked(votes.map { Candidate(it.key, it.value, conf[it.key] ?: 0f) })
        val isContent = markers.size >= MIN_MARKERS
        var (status, serial, suggestion) = decide(list, complete = failed == 0, contentPage = isContent)
        var reading = list
        var content = isContent
        var portrait = false
        val t = titled
        val footFound = t?.let { feet[it] }
        if (t != null && !footFound.isNullOrEmpty() && portraitUpright(t)) {
            val found = ranked(footFound.map { Candidate(it.key, it.value.first, it.value.second) })
            if (qrOnTop(t)) {
                val d = decide(found, complete = failed == 0)
                status = d.first; serial = d.second; suggestion = d.third
                reading = found; content = false; portrait = true
            } else if (isContent && found.size == 1) {
                status = SerialStatus.SUGGESTED; serial = null; suggestion = found[0].serial
                reading = found; content = false; portrait = true
            }
        }
        return Reading(status, serial, suggestion, reading, failed, content, portrait)
    }
}
