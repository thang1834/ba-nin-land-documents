package com.stephhoang.smartdoc.banin

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/**
 * Chế độ tripod trên máy chủ trung tâm: điện thoại gắn trên giá, người vận hành bấm Chụp trên máy tính — điện thoại tự chụp và gửi
 * ảnh. Đích của ảnh (hồ sơ / đơn, loại giấy, trang cần thay) nằm trong lệnh máy chủ giữ; điện thoại chỉ gửi ảnh kèm id lệnh.
 *
 * Vòng: bật (`tripod/bat` kèm cỡ ảnh) → hỏi lệnh (long-poll) → có lệnh thì chụp + gửi → hỏi tiếp. Mất mạng → chờ [retryMs] rồi hỏi
 * lại (máy chủ coi điện thoại đã rời chế độ tripod khi hai lượt hỏi cách nhau quá vài giây, nên không lùi dần). Máy khác bật tripod
 * (409 `bi_thay`) hay phiên hết hạn (401) → dừng, trả câu máy chủ báo.
 */
class TrungTamTripod(private val c: TrungTamClient, private val retryMs: Long = 1_500) {
    /** Dòng trạng thái màn tripod. `label`: nhãn lệnh đang chụp; `last`: kết quả lệnh trước; `warn`: [last] là lỗi; `offline`: mất mạng. */
    data class Ui(val line: String, val label: String? = null, val last: String? = null, val warn: Boolean = false, val offline: Boolean = false)

    /**
     * Chạy tới khi coroutine bị hủy (thoát màn) hoặc máy chủ cho thôi → câu báo lý do thôi. `shoot` chụp một ảnh JPEG độ phân giải
     * đầy đủ; ném lỗi khi chụp hỏng (câu lỗi gửi về máy tính).
     */
    suspend fun run(width: Int, height: Int, shoot: suspend (TrungTamClient.TripodCommand) -> ByteArray, show: (Ui) -> Unit): String {
        var ui = Ui("Đang bật chế độ tripod…")
        fun emit(u: Ui) { ui = u; show(u) }
        emit(ui)
        while (true) {
            try {
                val replaced = io { c.tripodOn(width, height) }
                emit(Ui(WAITING, last = replaced.takeIf { it.isNotBlank() }?.let { "Đã thay máy tripod trước ($it)" }))
                break
            } catch (e: BaNinError) {
                if (!e.network) return e.message ?: STOPPED
                emit(ui.copy(line = OFFLINE, offline = true)); delay(retryMs)
            }
        }
        while (true) {
            val cmd = try {
                io { c.tripodNext() }
            } catch (e: BaNinError) {
                if (!e.network) return e.message ?: STOPPED          // 409 bi_thay, 401 phiên hết hạn, lỗi khác của máy chủ
                emit(ui.copy(line = OFFLINE, offline = true)); delay(retryMs)
                continue
            }
            if (ui.offline) emit(ui.copy(line = WAITING, offline = false))
            if (cmd == null) continue
            emit(ui.copy(line = "Đang chụp…", label = cmd.label))
            val jpeg = try {
                shoot(cmd)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                val why = "Điện thoại không chụp được" + (e.message?.takeIf { it.isNotBlank() }?.let { " ($it)" } ?: "")
                runCatching { io { c.tripodError(cmd.id, why) } }
                emit(Ui(WAITING, last = "${cmd.label}: $why", warn = true))
                continue
            }
            emit(ui.copy(line = "Đang gửi ảnh…"))
            try {
                val label = io { c.tripodPhoto(cmd.id, jpeg) }
                emit(Ui(WAITING, last = "Đã gửi: ${label.ifBlank { cmd.label }}"))
            } catch (e: BaNinError) {
                when {
                    e.needsPairing -> return e.message ?: STOPPED
                    e.status == 409 && e.code == "het_han" -> emit(Ui(WAITING, last = "${cmd.label}: lệnh đã hết hạn — ảnh bỏ, máy tính bấm Chụp lại", warn = true))
                    e.network -> emit(Ui(WAITING, last = "${cmd.label}: chưa gửi được ảnh (mất kết nối) — máy tính bấm Chụp lại", warn = true))
                    else -> emit(Ui(WAITING, last = "${cmd.label}: ${e.message}", warn = true))
                }
            }
        }
    }

    /** Thoát màn: cắt lượt hỏi lệnh đang chờ rồi báo máy chủ tắt tripod (lỗi thì thôi — máy chủ tự coi là đã rời sau vài giây). */
    fun off() {
        c.cancelCalls()
        runCatching { c.tripodOff() }
    }

    private suspend fun <T> io(block: () -> T): T = withContext(Dispatchers.IO) { block() }

    companion object {
        const val WAITING = "Đang chờ lệnh chụp từ máy tính"
        const val OFFLINE = "Mất kết nối máy chủ — đang thử lại…"
        const val STOPPED = "Máy chủ đã tắt chế độ tripod của máy này"
    }
}
