package com.stephhoang.smartdoc.core.form

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.util.UUID

/**
 * Một địa bàn theo cấu hình trang Quản trị của Bá Nin (`config.cau_hinh_app`): tên, cấp, mã xã, dòng địa chỉ, xã cũ, thôn, tờ bản đồ
 * của thôn, thôn cũ, tên cũ trong địa chỉ. App không tự mang hay cho gõ tay danh sách địa bàn: lấy bản đóng trong APK lúc dựng
 * (`scripts/xuat_dia_ban_app.py`), đã ghép máy chủ trung tâm thì bản của máy chủ (`GET /api/v1/dia-ban/{id}/cau-hinh-app`) thay cho địa bàn đó.
 */
data class AreaInfo(
    /** Mã thư mục của Bá Nin: `bac_ninh/cam_ly`. */
    val code: String,
    val province: String,
    val commune: String,
    /** `Xã` / `Phường` / `Đặc khu`, trống khi Bá Nin chưa khai địa chỉ 2 cấp. */
    val level: String = "",
    val communeCode: String = "",
    /** Dòng địa chỉ của Bá Nin: `Xã Cẩm Lý`, `Thành phố Bắc Ninh`. */
    val newCommune: String = "",
    val newProvince: String = "",
    val oldCommunes: List<String> = emptyList(),
    val hamlets: List<String> = emptyList(),
    val hamletSheets: Map<String, List<String>> = emptyMap(),
    val oldHamlets: Map<String, Map<String, List<String>>> = emptyMap(),
    /** Tên cũ trong địa chỉ → thôn mới (một hay nhiều). */
    val addressRenames: Map<String, List<String>> = emptyMap(),
) {
    /** ID cố định theo mã địa bàn: đơn đã làm nhớ được địa bàn qua các lần cập nhật cấu hình. */
    val id: UUID get() = UUID.nameUUIDFromBytes("banin-dia-ban:$code".toByteArray())

    val title get() = (newCommune.ifBlank { listOf(level, commune).filter { it.isNotBlank() }.joinToString(" ") })

    /**
     * Địa bàn cho đơn (cùng dạng `LandLocality` của lõi Swift). Tỉnh lấy dòng địa chỉ của Bá Nin, không có thì "Tỉnh <tên>". Tên xã
     * gõ kèm cấp ("Xã Thử", "Phường Đáp Cầu") thì tách cấp ra, không thành "Xã Xã Thử".
     */
    val locality: LandLocality
        get() {
            val typed = LandLocality.Level.entries.firstOrNull { commune.startsWith(it.raw + " ", ignoreCase = true) }
            val name = typed?.let { commune.drop(it.raw.length + 1).trim() } ?: commune
            return LandLocality(
            id = id, level = LandLocality.Level.entries.firstOrNull { it.raw.equals(level, ignoreCase = true) } ?: typed ?: LandLocality.Level.COMMUNE, name = name,
            province = newProvince.ifBlank { if (province.isBlank() || Regex("^(Tỉnh|Thành phố) ", RegexOption.IGNORE_CASE).containsMatchIn(province)) province else "Tỉnh $province" },
            communeCode = communeCode, hamlets = hamlets,
            )
        }
}

/** Cả bộ cấu hình: phiên bản, lúc tạo (giờ máy Bá Nin), địa bàn đang làm của máy xuất, các địa bàn. */
data class AreaConfig(val version: Int, val createdAt: String, val current: String?, val areas: List<AreaInfo>) {
    fun area(code: String?) = areas.firstOrNull { it.code == code }
    fun area(id: UUID?) = areas.firstOrNull { it.id == id }

    /** Bản máy chủ thay các địa bàn cùng mã của bản này, địa bàn đang làm theo máy chủ. */
    fun mergedWith(server: AreaConfig?): AreaConfig {
        if (server == null) return this
        val codes = server.areas.map { it.code }.toSet()
        return AreaConfig(maxOf(version, server.version), server.createdAt, server.current ?: current, server.areas + areas.filter { it.code !in codes })
    }

    companion object {
        const val SUPPORTED = 1
        val EMPTY = AreaConfig(SUPPORTED, "", null, emptyList())

        private fun s(e: JsonElement?) = (e as? JsonPrimitive)?.takeIf { e !is JsonNull }?.content?.trim() ?: ""
        private fun list(e: JsonElement?) = (e as? JsonArray)?.map(::s)?.filter { it.isNotEmpty() } ?: emptyList()
        private fun lists(e: JsonElement?) = (e as? JsonObject)?.mapValues { (_, v) -> if (v is JsonArray) list(v) else listOf(s(v)).filter { it.isNotEmpty() } } ?: emptyMap()

        /** Đọc JSON của Bá Nin; phiên bản mới hơn app biết thì từ chối (để app báo cập nhật app thay vì hiểu sai). */
        fun read(text: String): AreaConfig {
            val o = Json.parseToJsonElement(text).jsonObject
            val version = (o["phien_ban"] as? JsonPrimitive)?.content?.toIntOrNull() ?: 0
            require(version in 1..SUPPORTED) { "Cấu hình địa bàn phiên bản $version, app này chỉ đọc tới $SUPPORTED — cập nhật app" }
            val areas = (o["dia_ban"] as? JsonArray).orEmpty().mapNotNull { e ->
                val a = e as? JsonObject ?: return@mapNotNull null
                val code = s(a["ma"]).ifEmpty { return@mapNotNull null }
                AreaInfo(
                    code = code, province = s(a["tinh"]), commune = s(a["xa"]), level = s(a["cap_xa"]), communeCode = s(a["ma_xa"]),
                    newCommune = s(a["xa_moi"]), newProvince = s(a["tinh_moi"]), oldCommunes = list(a["xa_cu"]), hamlets = list(a["thon"]),
                    hamletSheets = lists(a["to_ban_do"]),
                    oldHamlets = (a["thon_cu"] as? JsonObject)?.mapValues { (_, v) -> lists(v) } ?: emptyMap(),
                    addressRenames = lists(a["thon_doi"]),
                )
            }
            return AreaConfig(version, s(o["tao_luc"]), s(o["dang_lam"]).ifEmpty { null }, areas)
        }
    }
}
