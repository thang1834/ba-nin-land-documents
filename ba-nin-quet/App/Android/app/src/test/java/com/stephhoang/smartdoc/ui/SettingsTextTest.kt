package com.stephhoang.smartdoc.ui

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Cài đặt gọn cho người dùng thường (16/11/2026): màn Cài đặt chính và nhóm Tài khoản không còn chữ kỹ thuật (SHA-1, Google Cloud, địa
 * chỉ máy chủ, liên kết ghép, câu giải thích dài) — những thứ đó chỉ ở Cài đặt › Nâng cao. Kiểm trên mã nguồn như test tài liệu ↔ mã.
 */
class SettingsTextTest {
    private val ui = File("src/main/java/com/stephhoang/smartdoc/ui")

    /** Thân một hàm @Composable (từ `fun <tên>(` tới hàm kế tiếp ở đầu dòng). */
    private fun body(file: String, fn: String): String {
        val text = File(ui, file).readText()
        val start = text.indexOf("fun $fn(")
        assertTrue("không thấy $fn", start >= 0)
        val next = Regex("""\n(?:@Composable|@OptIn|private fun|fun |/\*\*)""").find(text, start + 10)?.range?.first ?: text.length
        return text.substring(start, next)
    }

    @Test fun mainSettingsHasNoTechnicalText() {
        val main = body("SettingsScreen.kt", "SettingsScreen") + body("BaNinViews.kt", "BaNinSettingsCard")
        for (t in listOf("SHA-1", "Google Cloud", "baseUrl}", "deviceName}", "?ghep=", "DriveSettingsCard", "Trang Quản trị", "trang Quản trị"))
            assertFalse("Cài đặt chính còn \"$t\"", main.contains(t))
        assertTrue(main.contains("Screen.AdvancedSettings"))
    }

    @Test fun formAreaHiddenWhenSignedIn() {
        // một địa bàn: đã đăng nhập máy chủ thì Địa bàn làm đơn theo Địa bàn của Tài khoản
        assertTrue(body("SettingsScreen.kt", "SettingsScreen").contains("if (!paired) IosSection(\"Đơn\")"))
    }

    @Test fun villageIsDropdown() {
        val card = body("BaNinViews.kt", "BaNinSettingsCard")
        assertTrue(card.contains("IosRow(\"Thôn\"") && card.contains("ExposedDropdownMenu("))
        assertFalse("thôn còn dạng hàng chip", card.contains("FilterChip("))
    }

    @Test fun advancedHoldsServerQrAndDrive() {
        val adv = body("SettingsScreen.kt", "AdvancedSettingsScreen")
        assertTrue(adv.contains("DriveSettingsCard") && adv.contains("Screen.Pair") && adv.contains("baseUrl"))
        assertTrue(body("DriveScreens.kt", "DriveSettingsCard").contains("SHA-1"))
    }

    @Test fun appUpdateAskedInSettingsDownloadedOnlyOnTap() {
        // tự cập nhật: ô Kiểm tra bản mới ở Cài đặt, hộp Có bản mới ở màn gốc; tải chỉ ở nút Cập nhật, mở app chỉ hỏi (lặng lẽ) khi đã đăng nhập
        assertTrue(body("SettingsScreen.kt", "SettingsScreen").contains("AppUpdateRows(model)"))
        val rows = body("AppUpdateViews.kt", "AppUpdateRows")
        assertTrue(rows.contains("IosRow(\"Kiểm tra bản mới\"") && rows.contains("updates.check(manual = true)"))
        assertFalse(rows.contains("download("))
        assertTrue(body("Root.kt", "Root").contains("AppUpdateDialog(model)"))
        val dialog = body("AppUpdateViews.kt", "AppUpdateDialog")
        assertTrue(dialog.contains("TextButton({ model.updates.download() }) { Text(\"Cập nhật\") }"))
        assertTrue(dialog.contains("canRequestPackageInstalls()") && dialog.contains("ACTION_MANAGE_UNKNOWN_APP_SOURCES"))
        assertTrue(dialog.contains("Text(r.notes"))                    // ghi chú phát hành máy chủ trả (--ghi-chu của script phát hành)
        val model = File("src/main/java/com/stephhoang/smartdoc/AppModel.kt").readText()
        assertTrue(Regex("""if \(banin\.ui\.value\.settings\.paired\) \{[\s\S]{0,80}updates\.check\(manual = false\)""").containsMatchIn(model))
        assertFalse(model.contains("updates.download"))
    }

    @Test fun loginShowsGoogleFirstOtherWaysOnRequest() {
        val pair = body("BaNinPairScreen.kt", "BaNinPairScreen")
        assertTrue(pair.contains("Cách khác (mã QR, máy chủ)"))
        // mã QR / liên kết ghép chỉ dựng sau khi mở "Cách khác"
        assertTrue(pair.indexOf("if (!other) { Spacer") in 0 until pair.indexOf("Hoặc dán liên kết ghép"))
    }
}
