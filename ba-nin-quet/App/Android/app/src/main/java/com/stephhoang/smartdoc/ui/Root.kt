package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.WindowInsets
import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.DocumentScanner
import androidx.compose.material.icons.filled.Badge
import androidx.compose.material.icons.filled.DocumentScanner
import androidx.compose.material.icons.filled.EditNote
import androidx.compose.material.icons.filled.LibraryAdd
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.ui.unit.dp
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.Alignment
import androidx.compose.material.icons.outlined.Map
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FabPosition
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.core.DocumentKind
import java.io.File
import kotlinx.coroutines.launch
import java.util.UUID

/** Màn hình trong ngăn xếp điều hướng. */
sealed interface Screen {
    data class Lot(val batchId: UUID) : Screen
    data class Case(val batchId: UUID, val caseId: UUID) : Screen
    data class Page(val batchId: UUID, val caseId: UUID, val kind: DocumentKind, val pageId: UUID) : Screen
    /** `raw`: chụp ảnh gửi thẳng đi (CCCD cho đơn trên máy tính, `don:<id>:<truoc|sau>`), không lưu vào lô. */
    data class Camera(val target: CaptureTarget, val raw: String? = null) : Screen
    data object Pair : Screen
    /** Chế độ tripod (máy chủ trung tâm): điện thoại trên giá, máy tính bấm Chụp. */
    data object Tripod : Screen
    data object Supplement : Screen
    /** Ký: `don:<id>` (đơn đang mở trên máy tính), `kybu:<id>` (ký bù đơn đã lưu) hoặc `form:<lô>:<hồ sơ>` (đơn làm trên điện thoại). */
    data class Sign(val purpose: String) : Screen
    data class FormLot(val batchId: UUID) : Screen
    data class FormEdit(val batchId: UUID, val caseId: UUID) : Screen
    data class FormPreview(val batchId: UUID, val caseId: UUID) : Screen
    data object Locality : Screen
    data object RemoteForm : Screen
    data object MapSetup : Screen
    /** Cài đặt › Nâng cao (máy chủ, mã QR, Google Drive). */
    data object AdvancedSettings : Screen
    /** Cách xem bản đồ trên máy chủ Bá Nin (tờ 2 cấp / từng bộ). */
    data object MapServerSetup : Screen
    data object DriveFolder : Screen
    /** `parcel`: số thửa cần chỉ ra khi mở (từ kết quả tìm). */
    data class MapSheet(val file: String, val parcel: Int?) : Screen
}

enum class Tab(val label: String, val icon: ImageVector) {
    HOME("Scan", Icons.Outlined.DocumentScanner),
    FORMS("Đơn", Icons.Outlined.Description),
    MAP("Bản đồ", Icons.Outlined.Map),
    SETTINGS("Cài đặt", Icons.Outlined.Settings),
}

class Nav {
    val stack = mutableStateListOf<Screen>()
    fun push(s: Screen) { stack.add(s) }
    fun pop() { if (stack.isNotEmpty()) stack.removeAt(stack.size - 1) }
    fun replaceTop(s: Screen) { pop(); push(s) }
}

@OptIn(ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun Root(model: AppModel) {
    val nav = remember { Nav() }
    var tab by rememberSaveable { mutableStateOf(Tab.HOME) }
    val snack = remember { SnackbarHostState() }
    val message by model.message.collectAsState()
    LaunchedEffect(message) { message?.let { snack.showSnackbar(it); model.say(null) } }
    BackHandler(enabled = nav.stack.isNotEmpty()) { nav.pop() }

    val scope = androidx.compose.runtime.rememberCoroutineScope()
    when (val top = nav.stack.lastOrNull()) {
        is Screen.Camera -> { CameraScreen(model, top.target, nav, top.raw); return }
        is Screen.Tripod -> { TripodScreen(model, nav); return }
        is Screen.Sign -> {
            val title = when {
                top.purpose.startsWith("kybu:") -> "Ký bù đơn đã lưu"
                top.purpose.startsWith("form:") -> "Chữ ký người làm đơn"
                else -> "Chữ ký cho đơn đang mở trên máy tính"
            }
            // họ tên người ký dưới dòng ký (đơn làm trên điện thoại), như khung ký của iPhone
            val signer = if (top.purpose.startsWith("form:")) top.purpose.split(":").let { p ->
                runCatching { model.batch(UUID.fromString(p[1]))?.cases?.firstOrNull { it.id == UUID.fromString(p[2]) }?.form?.form?.fullName }.getOrNull()
            }?.let { com.stephhoang.smartdoc.core.form.LandForm.tidy(it) } ?: "" else ""
            SignatureScreen(title, onCancel = { nav.pop() }, doneLabel = if (top.purpose.startsWith("form:")) "Lưu chữ ký" else "Gửi chữ ký", name = signer) { png ->
                nav.pop()
                if (top.purpose.startsWith("form:")) {
                    val (_, b, c) = top.purpose.split(":", limit = 3)
                    model.saveSignature(UUID.fromString(b), UUID.fromString(c), png)
                    return@SignatureScreen
                }
                scope.launch {
                    val (kind, id) = top.purpose.split(":", limit = 2)
                    runCatching { if (kind == "kybu") model.banin.lateSign(id, png) else model.banin.formPhoto(id, "chu_ky", png, true) }
                        .onSuccess { model.say("Đã gửi chữ ký") }.onFailure { model.say(it.message ?: "Chưa gửi được chữ ký") }
                }
            }
            return
        }
        is Screen.Page -> { PageScreen(model, top, nav); return }
        is Screen.FormPreview -> { FormPreviewScreen(model, top.batchId, top.caseId, nav); return }
        else -> {}
    }

    // Nút chụp giữa thanh dưới (như iPhone): khu Scan quét sổ vào lô đang mở hay lô hôm nay; khu Đơn chụp căn cước làm đơn mới.
    val top0 = nav.stack.lastOrNull()
    val barVisible = top0 == null || top0 is Screen.Lot || top0 is Screen.FormLot
    val banin by model.banin.ui.collectAsState()
    val picker = rememberImagePicker { uris ->
        scope.launch {
            val lot = (nav.stack.lastOrNull() as? Screen.Lot)?.batchId
            val t = model.importImages(CaptureTarget(lot, null, DocumentKind.GCN), uris)
            if (t.batchId != null && t.caseId != null) nav.push(Screen.Case(t.batchId, t.caseId))
        }
    }
    fun newCardForm() = scope.launch {
        val (b, c) = model.newForm()
        nav.push(Screen.FormEdit(b, c)); nav.push(Screen.Camera(CaptureTarget(b, c, DocumentKind.GT)))
    }
    fun capture() {
        if (tab == Tab.FORMS) { newCardForm(); return }
        val lot = (nav.stack.lastOrNull() as? Screen.Lot)?.batchId
        nav.push(Screen.Camera(CaptureTarget(lot, null, DocumentKind.GCN)))
    }
    val tripod = if (banin.settings.paired) CaptureMenuItem("Chế độ tripod", Icons.Filled.Videocam) { nav.push(Screen.Tripod) } else null
    val menu = if (tab == Tab.FORMS) listOfNotNull(
        CaptureMenuItem("Chụp căn cước làm đơn", Icons.Filled.Badge) { newCardForm() },
        CaptureMenuItem("Đơn mới để trống", Icons.Filled.EditNote) { scope.launch { val (b, c) = model.newForm(); nav.push(Screen.FormEdit(b, c)) } },
        tripod,
    ) else listOfNotNull(
        CaptureMenuItem("Quét sổ", Icons.Filled.DocumentScanner) { capture() },
        CaptureMenuItem("Nhập ảnh GCN", Icons.Filled.PhotoLibrary) { picker.pickImages() },
        if (banin.settings.paired) CaptureMenuItem("Chụp bổ sung (Bá Nin)", Icons.Filled.LibraryAdd) { nav.push(Screen.Supplement) } else null,
        tripod,
    )

    Scaffold(
        snackbarHost = { SnackbarHost(snack, Modifier.padding(bottom = if (barVisible) TabBarClearance else 0.dp)) },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        // bàn phím mở: vùng nội dung thu lên trên bàn phím để ô đang gõ không bị che (màn cuộn tự cuộn tới ô đó)
        Box(Modifier.padding(pad).consumeWindowInsets(pad).imePadding().fillMaxSize()) {
            when (val top = nav.stack.lastOrNull()) {
                is Screen.Lot -> LotScreen(model, top.batchId, nav, snack)
                is Screen.Case -> CaseScreen(model, top.batchId, top.caseId, nav, snack)
                is Screen.Pair -> BaNinPairScreen(model, nav)
                is Screen.Supplement -> SupplementScreen(model, nav)
                is Screen.FormLot -> FormLotScreen(model, top.batchId, nav)
                is Screen.FormEdit -> FormEditScreen(model, top.batchId, top.caseId, nav)
                is Screen.Locality -> LocalityScreen(model, nav)
                is Screen.RemoteForm -> RemoteFormScreen(model, nav)
                is Screen.MapSetup -> MapSetupScreen(model, nav)
                is Screen.AdvancedSettings -> AdvancedSettingsScreen(model, nav)
                is Screen.MapServerSetup -> MapServerSetupScreen(model, nav)
                is Screen.DriveFolder -> DriveFolderScreen(model, nav)
                is Screen.MapSheet -> MapSheetScreen(model, top.file, top.parcel, nav)
                else -> when (tab) {
                    Tab.HOME -> HomeScreen(model, nav)
                    Tab.FORMS -> FormsHome(model, nav)
                    Tab.MAP -> MapHome(model, nav)
                    Tab.SETTINGS -> SettingsScreen(model, nav)
                }
            }
            // như iOS: thanh dưới ẩn khi bàn phím mở (không nổi lên che ô đang gõ)
            if (barVisible && !WindowInsets.isImeVisible) FloatingTabBar(tab, { if (it == tab) nav.stack.clear() else { nav.stack.clear(); tab = it } }, ::capture, menu,
                Modifier.align(Alignment.BottomCenter))
            AppUpdateDialog(model)
        }
    }
}

/** Mở bảng chia sẻ của hệ thống cho một file (PDF / ZIP). */
fun shareFile(context: android.content.Context, file: File, mime: String) {
    val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = mime
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(send, file.name))
}

@Composable
fun rememberContext() = LocalContext.current
