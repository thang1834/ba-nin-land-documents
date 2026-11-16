package com.stephhoang.smartdoc.form

import android.content.Context
import android.graphics.BitmapFactory
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.Naming
import com.stephhoang.smartdoc.core.form.AreaConfig
import com.stephhoang.smartdoc.core.form.AreaInfo
import com.stephhoang.smartdoc.core.form.CitizenCardQr
import com.stephhoang.smartdoc.core.form.LandForm
import com.stephhoang.smartdoc.core.form.LandFormCase
import com.stephhoang.smartdoc.core.form.LandFormComposer
import com.stephhoang.smartdoc.core.form.LandFormExportCheck
import com.stephhoang.smartdoc.core.form.LandFormJson
import com.stephhoang.smartdoc.core.form.LandFormRecord
import com.stephhoang.smartdoc.core.form.LandFormTemplate
import com.stephhoang.smartdoc.core.form.LandLocality
import com.stephhoang.smartdoc.core.form.LandParcel
import com.stephhoang.smartdoc.core.form.LandUseCatalog
import com.stephhoang.smartdoc.core.form.numberSameParcelForms
import com.stephhoang.smartdoc.media.AndroidDocxFonts
import com.stephhoang.smartdoc.media.DocxPdf
import com.stephhoang.smartdoc.media.Images
import com.stephhoang.smartdoc.media.PdfExport
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import java.io.File
import java.io.FileOutputStream
import java.time.Instant
import java.time.LocalDate
import java.util.UUID
import java.util.concurrent.TimeUnit
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * Đơn đăng ký đất đai trên điện thoại: địa bàn và những gì app nhớ (như `FormMemory` của iPhone), lô đơn theo ngày,
 * đọc mã QR thẻ căn cước để điền họ tên + số, dựng PDF đơn từ mẫu Word của lõi, xuất ZIP `<thôn>/<mã>/<mã>_GCN.pdf`.
 */
class FormService(private val context: Context, private val store: BatchStore) {
    private val prefs = context.getSharedPreferences("land_forms", Context.MODE_PRIVATE)
    val fonts by lazy { AndroidDocxFonts(context) }
    val catalog: Pair<List<LandUseCatalog.Code>, List<LandUseCatalog.Code>> by lazy {
        runCatching { LandUseCatalog.groups(context.assets.open("LandForms/land-classification-codes.json").use { String(it.readBytes()) }) }
            .getOrDefault(emptyList<LandUseCatalog.Code>() to emptyList())
    }

    fun template(name: String): ByteArray = context.assets.open("LandForms/$name.docx").use { it.readBytes() }

    // ---- địa bàn: cấu hình trang Quản trị của Bá Nin (đóng trong APK + bản của máy chủ trung tâm), không gõ tay

    /** Bản đóng trong APK lúc dựng (`assets/dia_ban/dia_ban.json`, do `scripts/xuat_dia_ban_app.py` xuất); APK dựng không kèm thì rỗng. */
    val bundledAreas: AreaConfig by lazy {
        runCatching { AreaConfig.read(context.assets.open("dia_ban/dia_ban.json").use { String(it.readBytes()) }) }.getOrDefault(AreaConfig.EMPTY)
    }

    private val serverAreaFile = File(context.filesDir, "SmartDoc/dia_ban_may_chu.json")
    private val _areas = MutableStateFlow(load())
    /** Cấu hình đang dùng: bản trong APK, địa bàn nào máy chủ đã gửi thì theo máy chủ. */
    val areas: StateFlow<AreaConfig> = _areas.asStateFlow()

    private fun serverAreas(): AreaConfig? = runCatching { AreaConfig.read(serverAreaFile.readText()) }.getOrNull()
    private fun load() = bundledAreas.mergedWith(serverAreas())

    /** Lúc máy chủ gửi bản gần nhất (giờ máy Bá Nin), null khi chưa lấy lần nào. */
    val serverAreasAt: String? get() = serverAreas()?.createdAt

    /** Nhận bản của máy chủ (`GET /api/dia-ban`): kiểm đọc được rồi mới ghi. Địa bàn làm đơn theo địa bàn đang đăng nhập trên máy chủ
     *  (đổi địa bàn ở Cài đặt › Tài khoản thì đơn cũng đổi theo — Cài đặt không còn ô Địa bàn làm đơn riêng khi đã đăng nhập). */
    fun saveServerAreas(json: String): AreaConfig {
        val cfg = AreaConfig.read(json)
        serverAreaFile.parentFile?.mkdirs()
        val tmp = File(serverAreaFile.parentFile, serverAreaFile.name + ".tam")
        tmp.writeText(json)
        serverAreaFile.delete(); tmp.renameTo(serverAreaFile)
        cfg.current?.let { prefs.edit().putString("area", it).apply() }
        _areas.value = load()
        return cfg
    }

    /** Địa bàn đang làm trên máy này (mã `tinh/xa`); chưa chọn thì địa bàn đang làm của máy Bá Nin, rồi địa bàn đầu tiên. */
    var currentAreaCode: String?
        get() = prefs.getString("area", null)?.takeIf { areas.value.area(it) != null } ?: areas.value.current?.takeIf { areas.value.area(it) != null }
            ?: areas.value.areas.firstOrNull()?.code
        set(v) { prefs.edit().putString("area", v).apply(); _areas.value = _areas.value }

    val currentArea: AreaInfo? get() = areas.value.area(currentAreaCode)
    val currentLocality: LandLocality? get() = currentArea?.locality

    /** Địa bàn cho một đơn: theo cấu hình mới nhất nếu đơn thuộc một địa bàn trong cấu hình, không thì địa bàn ghi trong đơn. */
    fun localityFor(stored: LandLocality?): LandLocality? =
        stored?.let { areas.value.area(it.id)?.locality ?: it.takeIf { l -> LandForm.tidy(l.name).isNotEmpty() } } ?: currentLocality

    var lastTemplate: LandFormTemplate
        get() = LandFormTemplate.of(prefs.getString("template", null))
        set(v) = prefs.edit().putString("template", v.raw).apply()

    fun lastHamlet(locality: LandLocality): String? = runCatching { Json.parseToJsonElement(prefs.getString("hamlets", "{}")!!).jsonObject[locality.id.toString()]?.let { (it as JsonPrimitive).content } }.getOrNull()

    fun rememberHamlet(locality: LandLocality, hamlet: String) {
        val m = runCatching { Json.parseToJsonElement(prefs.getString("hamlets", "{}")!!).jsonObject.toMutableMap() }.getOrDefault(mutableMapOf())
        m[locality.id.toString()] = JsonPrimitive(hamlet)
        prefs.edit().putString("hamlets", JsonObject(m).toString()).apply()
    }

    /** Mặc định của thửa: chỉ loại đất, thời hạn, nguồn gốc (địa chỉ cố ý không nhớ). */
    var parcelDefaults: LandParcel
        get() = runCatching { LandFormJson.readParcel(Json.parseToJsonElement(prefs.getString("parcel", "{}")!!).jsonObject) }.getOrDefault(LandParcel())
        set(v) = prefs.edit().putString("parcel", LandFormJson.parcel(LandParcel(landUse = v.landUse, term = v.term, origin = v.origin)).toString()).apply()

    // ---- lô và hồ sơ đơn

    fun formBatch(date: LocalDate): Batch? = store.list().firstOrNull { it.isLandForm && Naming.batchDate(it.name) == date }

    /** Đơn mới trong lô đơn hôm nay: mẫu, địa bàn, thôn nhớ lần trước, địa chỉ theo thôn. */
    fun newRecord(): LandFormRecord {
        val template = lastTemplate
        val locality = currentLocality
        val hamlet = locality?.let { lastHamlet(it) }?.takeIf { h -> locality.hamlets.isEmpty() || h in locality.hamlets } ?: ""
        val defaults = parcelDefaults
        val address = if (locality != null && hamlet.isNotEmpty()) locality.address(hamlet) else ""
        val parcel = LandParcel(address = address, landUse = template.fixedLandCode ?: defaults.landUse, term = defaults.term.ifEmpty { if (template == LandFormTemplate.RESIDENTIAL) "Lâu dài" else "" }, origin = defaults.origin)
        return LandFormRecord(LandForm(template = template, address = address, parcel = parcel), locality, hamlet)
    }

    /** Ghi lô đơn: đánh số đơn cùng thửa, đặt `modifiedAt` cho hồ sơ đã đổi. */
    fun commitFormBatch(old: Batch?, next: Batch): Batch {
        val numbered = next.numberSameParcelForms()
        val now = Instant.now()
        val stamped = numbered.copy(cases = numbered.cases.map { c -> if (old?.cases?.firstOrNull { it.id == c.id } == c) c else c.copy(modifiedAt = now) })
        return store.commit(stamped, now)
    }

    // ---- căn cước: mã QR

    private val scanner by lazy { BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()) }

    /** Đọc mã QR thẻ căn cước trên ảnh (ảnh gốc toàn khung trước, rồi bản đã cắt thẻ, rồi phóng góc trên phải). */
    fun readCard(files: List<File>): CitizenCardQr.Info? {
        for (f in files) {
            val bmp = Images.decodeFile(f, 3000) ?: continue
            val tries = listOf(bmp) + runCatching {
                val w = bmp.width; val h = bmp.height
                val corner = android.graphics.Bitmap.createBitmap(bmp, (w * 0.45).toInt(), 0, w - (w * 0.45).toInt(), (h * 0.6).toInt())
                listOf(android.graphics.Bitmap.createScaledBitmap(corner, corner.width * 2, corner.height * 2, true))
            }.getOrDefault(emptyList())
            for (b in tries) {
                val codes = runCatching { Tasks.await(scanner.process(InputImage.fromBitmap(b, 0)), 20, TimeUnit.SECONDS) }.getOrNull() ?: continue
                codes.mapNotNull { it.rawValue }.firstNotNullOfOrNull(CitizenCardQr::parse)?.let { return it }
            }
        }
        return null
    }

    // ---- PDF

    private fun signatureBytes(batch: Batch, r: LandFormRecord) = r.signature?.let { store.pageFile(batch.id, it) }?.takeIf { it.exists() }?.readBytes()

    private fun cardBytes(batch: Batch, c: CaseRecord): List<ByteArray> = c.gtPages.take(2).mapNotNull { p ->
        val f = store.pageFile(batch.id, p.file)
        if (!f.exists()) null else if (p.rotation % 360 == 0 && p.file.endsWith(".jpg", true)) f.readBytes()
        else Images.decodeFile(f, 2000)?.let { Images.jpeg(Images.rotate(it, p.rotation), 92) }
    }

    /** PDF đơn (kèm trang căn cước khi `withCards` và hồ sơ có GT) như sẽ in. */
    fun formPdf(batch: Batch, c: CaseRecord, withCards: Boolean): ByteArray {
        val r = c.form ?: error("Không phải hồ sơ đơn")
        val out = LandFormComposer.compose(r, signatureBytes(batch, r), if (withCards) cardBytes(batch, c) else emptyList(), ::template, fonts)
        return DocxPdf.write(out.plan, fonts)
    }

    /** ZIP lô đơn: `<thôn>/<mã>/<mã>_GCN.pdf` (trang quét nếu có, không thì đơn app dựng) và `<mã>_GT.pdf` khi có GT. */
    fun exportZip(batch: Batch, dir: File): Result<File> {
        val check = LandFormExportCheck.check(batch)
        if (!check.canExport) return Result.failure(IllegalStateException(check.blockers.first()))
        dir.mkdirs()
        val zip = File(dir, "Đơn đăng ký ${Naming.sanitizedBatchName(batch.name)}.zip")
        val tmp = File(dir, "tam").apply { deleteRecursively(); mkdirs() }
        val hamlets = HashMap<String, String>()
        return runCatching {
            ZipOutputStream(FileOutputStream(zip)).use { z ->
                for (c in LandFormExportCheck.filled(batch)) {
                    val r = c.form ?: continue
                    val code = LandFormCase.folderName(r.code!!)!!
                    val typed = LandFormCase.folderName(r.tidyHamlet)!!
                    val hamlet = hamlets.getOrPut(typed.lowercase()) { typed }
                    for (kind in DocumentKind.entries) {
                        if (kind == DocumentKind.GT && c.gtPages.isEmpty()) continue
                        val name = LandFormCase.fileName(code, kind)
                        val pages = c.pages(kind)
                        val bytes = if (pages.isNotEmpty()) File(tmp, name).also { PdfExport.writePdf(store, batch, pages, it) }.readBytes()
                        else formPdf(batch, c, withCards = false)
                        z.putNextEntry(ZipEntry("$hamlet/$code/$name"))
                        z.write(bytes)
                        z.closeEntry()
                    }
                }
            }
            tmp.deleteRecursively()
            zip
        }
    }
}
