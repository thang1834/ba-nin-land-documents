package com.stephhoang.smartdoc.ui

import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Map
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FabPosition
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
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
    data object Supplement : Screen
    /** Ký: `don:<id>` (đơn đang mở trên máy tính), `kybu:<id>` (ký bù đơn đã lưu) hoặc `form:<lô>:<hồ sơ>` (đơn làm trên điện thoại). */
    data class Sign(val purpose: String) : Screen
    data class FormLot(val batchId: UUID) : Screen
    data class FormEdit(val batchId: UUID, val caseId: UUID) : Screen
    data class FormPreview(val batchId: UUID, val caseId: UUID) : Screen
    data object Locality : Screen
    data object RemoteForm : Screen
}

enum class Tab(val label: String, val icon: ImageVector) {
    HOME("Trang chủ", Icons.Outlined.Home),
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

@OptIn(ExperimentalMaterial3Api::class)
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
        is Screen.Sign -> {
            val title = when {
                top.purpose.startsWith("kybu:") -> "Ký bù đơn đã lưu"
                top.purpose.startsWith("form:") -> "Chữ ký người làm đơn"
                else -> "Chữ ký cho đơn đang mở trên máy tính"
            }
            SignatureScreen(title, onCancel = { nav.pop() }, doneLabel = if (top.purpose.startsWith("form:")) "Lưu chữ ký" else "Gửi chữ ký") { png ->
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

    Scaffold(
        snackbarHost = { SnackbarHost(snack) },
        bottomBar = {
            if (nav.stack.isEmpty()) NavigationBar {
                Tab.entries.forEach { t ->
                    NavigationBarItem(selected = tab == t, onClick = { tab = t },
                        icon = { Icon(t.icon, contentDescription = null) }, label = { Text(t.label) })
                }
            }
        },
        floatingActionButton = {
            if (nav.stack.isEmpty() && tab == Tab.HOME) ExtendedFloatingActionButton(
                onClick = { nav.push(Screen.Camera(CaptureTarget(null, null, DocumentKind.GCN))) },
                icon = { Icon(Icons.Filled.CameraAlt, null) }, text = { Text("Quét sổ") })
        },
        floatingActionButtonPosition = FabPosition.Center,
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when (val top = nav.stack.lastOrNull()) {
                is Screen.Lot -> LotScreen(model, top.batchId, nav, snack)
                is Screen.Case -> CaseScreen(model, top.batchId, top.caseId, nav, snack)
                is Screen.Pair -> BaNinPairScreen(model, nav)
                is Screen.Supplement -> SupplementScreen(model, nav)
                is Screen.FormLot -> FormLotScreen(model, top.batchId, nav)
                is Screen.FormEdit -> FormEditScreen(model, top.batchId, top.caseId, nav)
                is Screen.Locality -> LocalityScreen(model, nav)
                is Screen.RemoteForm -> RemoteFormScreen(model, nav)
                else -> when (tab) {
                    Tab.HOME -> HomeScreen(model, nav)
                    Tab.FORMS -> FormsHome(model, nav)
                    Tab.MAP -> LaterScreen("Bản đồ", "Làm ở giai đoạn 4: tờ bản đồ JSON tải từ Google Drive, tìm tờ / thửa / chủ.")
                    Tab.SETTINGS -> SettingsScreen(model, nav)
                }
            }
        }
    }
}

@Composable
fun LaterScreen(title: String, text: String) {
    Column(Modifier.fillMaxSize().padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = androidx.compose.foundation.layout.Arrangement.Center) {
        Text(title, style = MaterialTheme.typography.titleLarge)
        Text(text, style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center,
            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp))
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
