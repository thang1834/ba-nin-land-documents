package com.stephhoang.smartdoc.banin

import kotlinx.serialization.json.JsonObject
import java.io.IOException

/** Lỗi máy chủ trả về (`{"loi": "…", "ma": "…"}`) kèm mã HTTP; 0 là lỗi mạng. `code` là trường `ma` (null khi máy chủ không ghi). */
class BaNinError(val status: Int, message: String, cause: Throwable? = null, val code: String? = null) : IOException(message, cause) {
    val needsPairing get() = status == 401
    val network get() = status == 0 || status >= 500
}

/** Phần API hàng gửi hồ sơ cần (để test bằng máy chủ giả); bản thật là [TrungTamClient]. */
interface BaNinApi {
    /** `key`: khóa chống gửi trùng (`Idempotency-Key`). */
    fun create(village: String, key: String? = null): BaNinProtocol.Case
    fun case(id: String): BaNinProtocol.Case
    fun upload(id: String, kind: String, jpeg: ByteArray, op: String, replace: String?): Uploaded
    fun deletePage(id: String, pageId: String): Int
    fun setCode(id: String, code: String, rev: Int): JsonObject
    fun complete(id: String, rev: Int): JsonObject
    fun cancel(id: String): JsonObject

    data class Uploaded(val page: BaNinProtocol.Page, val rev: Int, val already: Boolean)
}
