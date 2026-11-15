package com.stephhoang.smartdoc.core.drive

import java.io.File
import java.security.MessageDigest
import java.text.Normalizer
import java.time.Instant
import java.time.ZoneId

/** Một file cần đưa lên: `folders` là đường thư mục dưới thư mục gốc (`["5/11", "An Đức"]`). */
data class UploadItem(val folders: List<String>, val name: String, val file: File) {
    val path get() = (folders + name).joinToString("/")
}

/** Kết quả một lượt tải lên. */
data class UploadReport(
    val uploaded: List<String> = emptyList(),
    val already: List<String> = emptyList(),
    /** Trên Drive đã có file cùng tên khác nội dung: không ghi đè. */
    val conflicts: List<String> = emptyList(),
    val failed: List<Pair<String, String>> = emptyList(),
) {
    val complete get() = conflicts.isEmpty() && failed.isEmpty()
}

/**
 * Đưa file lên Drive như app iPhone (`DriveUploader.swift`): tìm thư mục theo tên trong thư mục cha (không phân biệt hoa thường,
 * giữ dấu, `02/11` = `2/11`), thiếu thì tạo; trùng tên chọn thư mục của mình rồi thư mục cũ nhất. File cùng tên cùng md5 đã có thì
 * bỏ qua, cùng tên khác nội dung thì báo xung đột, không ghi đè; app không xóa, không sửa gì trên Drive.
 */
class DriveUploader(private val drive: DriveClient) {
    companion object {
        private val DAY = Regex("""^(\d{1,2})[./](\d{1,2})""")

        /** Thư mục ngày `d/m` (không số 0 đầu) từ tên lô `dd.MM.yy…`, không được thì từ ngày tạo lô. */
        fun dayFolder(lotName: String, createdAt: Instant, zone: ZoneId = ZoneId.systemDefault()): String {
            DAY.find(lotName.trim())?.let { return "${it.groupValues[1].toInt()}/${it.groupValues[2].toInt()}" }
            val d = createdAt.atZone(zone).toLocalDate()
            return "${d.dayOfMonth}/${d.monthValue}"
        }

        /** Khóa so tên thư mục / file: gọn, NFC, chữ thường; tên dạng ngày thành `d/m`. */
        fun key(name: String): String {
            val t = Normalizer.normalize(name.trim(), Normalizer.Form.NFC).lowercase()
            val m = Regex("""^(\d{1,2})/(\d{1,2})$""").find(t) ?: return t
            return "${m.groupValues[1].toInt()}/${m.groupValues[2].toInt()}"
        }

        fun md5(f: File): String {
            val md = MessageDigest.getInstance("MD5")
            f.inputStream().use { s -> val b = ByteArray(1 shl 16); while (true) { val n = s.read(b); if (n < 0) break; md.update(b, 0, n) } }
            return md.digest().joinToString("") { "%02x".format(it) }
        }

        /** Thư mục con của một địa bàn trong kho Bá Nin (`<xã>/dau_vao/…`): gốc tải lên có nó thì lô vào thẳng thư mục thôn. */
        const val KHO_INPUT = "dau_vao"

        /** Đường thư mục của một hồ sơ quét: kho → `dau_vao/ho_so_quet/<thôn>/<seri>` (Bước 4 đọc), khác → `<d/m>/<thôn>`. */
        fun scanFolders(kho: Boolean, day: String, hamlet: String, serial: String) =
            if (kho) listOf(KHO_INPUT, "ho_so_quet", hamlet, serial) else listOf(day, hamlet)

        /** Đường thư mục của một đơn: kho → `dau_vao/bieu_mau_da_ky/<thôn>/<mã>` (Bước 4 OCR đơn đọc), khác → `<d/m>/<thôn>_DKDD/<mã>`. */
        fun formFolders(kho: Boolean, day: String, hamlet: String, code: String) =
            if (kho) listOf(KHO_INPUT, "bieu_mau_da_ky", hamlet, code) else listOf(day, hamlet + "_DKDD", code)

        /** Chọn một trong các thư mục trùng tên: của mình trước, rồi cũ nhất. */
        fun pick(list: List<DriveFile>): DriveFile? = list.sortedWith(compareBy<DriveFile> { !it.ownedByMe }.thenBy { it.createdTime ?: "" }).firstOrNull()
    }

    private val folders = HashMap<String, String>()           // đường thư mục (khóa) → ID
    private val listings = HashMap<String, List<DriveFile>>()  // ID thư mục → con

    private fun kids(id: String) = listings.getOrPut(id) { drive.children(id) }

    /** `root` là thư mục một địa bàn của kho Bá Nin (có thư mục `dau_vao`). */
    fun isKhoArea(root: String) = kids(root).any { it.isFolder && key(it.name) == KHO_INPUT }

    /** ID thư mục theo đường `names` dưới `root`, tạo phần còn thiếu. */
    fun folder(root: String, names: List<String>): String {
        var parent = root
        var path = ""
        for (n in names) {
            path += "/" + key(n)
            parent = folders.getOrPut(path) { child(parent, n) }
        }
        return parent
    }

    private fun child(parent: String, name: String): String {
        fun find() = pick(kids(parent).filter { it.isFolder && key(it.name) == key(name) })
        find()?.let { return it.id }
        var attempt = 0
        while (true) {
            val made = try { drive.createFolder(name, parent) } catch (e: DriveError) {
                if (e.auth || e.status in 400..499 && e.status != 429 || ++attempt >= 3) throw e
                null
            }
            // đồng nghiệp có thể vừa tạo cùng thư mục: liệt kê lại và chọn theo luật chung
            listings.remove(parent)
            find()?.let { return it.id }
            if (made != null) return made.id
        }
    }

    /** Đưa các file lên; lỗi một file không dừng cả lượt (trừ khi phải đăng nhập lại / bị dừng). */
    fun upload(root: String, items: List<UploadItem>, cancelled: () -> Boolean = { false },
               progress: (index: Int, count: Int, sent: Long, total: Long) -> Unit = { _, _, _, _ -> }): UploadReport {
        val uploaded = ArrayList<String>(); val already = ArrayList<String>(); val conflicts = ArrayList<String>(); val failed = ArrayList<Pair<String, String>>()
        val total = items.sumOf { it.file.length() }
        var done = 0L
        items.forEachIndexed { i, item ->
            if (cancelled()) throw DriveError("Đã dừng tải lên")
            progress(i, items.size, done, total)
            try {
                val parent = folder(root, item.folders)
                val local = md5(item.file)
                val same = kids(parent).filter { !it.isFolder && key(it.name) == key(item.name) }
                when {
                    same.any { it.md5 == local } -> already += item.path
                    same.isNotEmpty() -> conflicts += item.path
                    else -> {
                        val base = done
                        val f = drive.upload(item.name, parent, item.file) { sent -> progress(i, items.size, base + sent, total) }
                        if (f.md5 != null && f.md5 != local) throw DriveError("Drive nhận file lệch nội dung (md5) — tải lại")
                        if (f.parents.isNotEmpty() && parent !in f.parents) throw DriveError("Drive đặt file sai thư mục")
                        listings[parent] = kids(parent) + f
                        uploaded += item.path
                    }
                }
            } catch (e: DriveError) {
                if (e.auth) throw e
                failed += item.path to (e.message ?: "lỗi")
            }
            done += item.file.length()
        }
        progress(items.size, items.size, total, total)
        return UploadReport(uploaded, already, conflicts, failed)
    }
}
