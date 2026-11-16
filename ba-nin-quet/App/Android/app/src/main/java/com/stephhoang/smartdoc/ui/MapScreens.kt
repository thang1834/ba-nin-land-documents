package com.stephhoang.smartdoc.ui

import androidx.compose.material.icons.filled.Error
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.height
import androidx.compose.material.icons.outlined.Map
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.core.drive.DriveError
import com.stephhoang.smartdoc.core.map.MapArea
import com.stephhoang.smartdoc.core.map.MapBox
import com.stephhoang.smartdoc.core.map.MapParcel
import com.stephhoang.smartdoc.core.map.MapSearch
import com.stephhoang.smartdoc.core.map.MapSet
import com.stephhoang.smartdoc.core.map.MapSheet
import com.stephhoang.smartdoc.core.map.ServerMapList
import com.stephhoang.smartdoc.core.map.ServerView
import com.stephhoang.smartdoc.drive.GoogleAccount
import kotlinx.coroutines.launch
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.outlined.Layers
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.unit.IntOffset
import com.stephhoang.smartdoc.core.map.Basemap
import com.stephhoang.smartdoc.core.map.MapPlane
import com.stephhoang.smartdoc.core.map.WebMercator
import com.stephhoang.smartdoc.map.TileLoader
import kotlin.math.ceil
import kotlin.math.floor
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.filled.CheckBox
import androidx.compose.material.icons.outlined.CheckBoxOutlineBlank
import com.stephhoang.smartdoc.core.map.OwnerLabel
import java.util.Locale
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/** Đăng nhập Google (quyền `scopes`) rồi chạy `then`; màn đồng ý của Google mở khi cần. */
@Composable
fun rememberGoogleSignIn(model: AppModel, scopes: List<String> = GoogleAccount.READ, then: () -> Unit): () -> Unit {
    val scope = rememberCoroutineScope()
    var pending by remember { mutableStateOf<(() -> Unit)?>(null) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { res ->
        scope.launch {
            runCatching { model.google.finishAuthorize(res.resultCode, res.data, scopes) }
                .onSuccess { model.google.lastError.value = null; pending?.invoke() }
                .onFailure { fail(model, it) }
        }
    }
    return {
        pending = then
        scope.launch {
            runCatching { model.google.authorize(scopes) }
                .onSuccess { pi -> if (pi != null) launcher.launch(IntentSenderRequest.Builder(pi).build()) else { model.google.lastError.value = null; then() } }
                .onFailure { fail(model, it) }
        }
    }
}

/** Báo lỗi đăng nhập: thông báo nổi + giữ dòng lỗi trên màn hình (thông báo nổi tắt nhanh, dễ tưởng "không thấy gì"). */
private fun fail(model: AppModel, e: Throwable) {
    val text = googleError(model, e)
    model.google.lastError.value = text
    model.say(text)
}

/** Dòng lỗi đăng nhập Google gần nhất, đặt dưới nút đăng nhập. */
@Composable
fun GoogleSignInError(model: AppModel) {
    val err by model.google.lastError.collectAsState()
    err?.let { Text(it, color = Orange, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp)) }
}

/** Lỗi Play Services đọc khó (mã số) — nói rõ phải làm gì. */
fun googleError(model: AppModel, e: Throwable): String = model.google.explain(e)

/**
 * Tab Bản đồ: bản đã tải, tìm tờ / thửa / chủ, danh sách tờ. Đã đăng nhập máy chủ Bá Nin → tải từ máy chủ, mặc định **tờ 2 cấp** (mọi bộ
 * thuộc xã cũ, như trang Bản đồ trên máy tính); chưa đăng nhập → kho Drive theo bộ như trước.
 */
@Composable
fun MapHome(model: AppModel, nav: Nav) {
    val ui by model.maps.ui.collectAsState()
    val email by model.google.email.collectAsState()
    val banin by model.banin.ui.collectAsState()
    var query by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val setup = rememberGoogleSignIn(model) { nav.push(Screen.MapSetup) }
    val resync = rememberGoogleSignIn(model) { model.maps.sync() }
    val chosen = ui.chosen
    val onServer = chosen?.set?.server != null
    val paired = banin.settings.paired
    var asking by remember { mutableStateOf(false) }
    // cách xem mặc định của máy chủ (tờ 2 cấp nếu địa bàn có bảng xã cũ) rồi tải
    val useServer: () -> Unit = {
        if (!asking) scope.launch {
            asking = true
            runCatching { model.maps.serverList() }.onSuccess { model.maps.chooseServer(it) }
                .onFailure { model.say(it.message ?: "Không đọc được bản đồ trên máy chủ Bá Nin") }
            asking = false
        }
    }
    val hits = remember(query, ui.index) { if (query.isBlank()) emptyList() else MapSearch.search(ui.index, query, null) }
    val counts = remember(ui.index) { ui.index.associate { it.sheet to it.parcels.size } }

    // như khu Bản đồ của iPhone: ô tìm trên cùng, nhóm của địa bàn với các tờ (biểu tượng bản đồ màu nhấn, "N thửa", mũi tên)
    LazyColumn(Modifier.fillMaxSize()) {
        if (chosen != null && ui.index.isNotEmpty()) item {
            IosSearchField(query, { query = it }, "Tờ/thửa (7/12) hoặc tên chủ", Modifier.padding(horizontal = 16.dp).padding(top = 8.dp))
        }
        item {
            if (chosen == null && paired) {
                IosEmpty(Icons.Outlined.Map, "Chưa có bản đồ", "Tờ bản đồ của ${banin.settings.area.ifBlank { "địa bàn đang làm" }} trên máy chủ Bá Nin, "
                    + "xem theo tờ 2 cấp (mọi bộ của các xã cũ), chủ đã ghép kết quả Bước 1. Các tờ tải về máy, xem được khi không có mạng.")
                Column(Modifier.fillMaxWidth().padding(horizontal = 32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Button(useServer, enabled = !asking) { Text(if (asking) "Đang đọc bản đồ trên máy chủ…" else "Tải bản đồ từ máy chủ Bá Nin") }
                    TextButton(setup) { Text("Hoặc lấy từ kho Drive") }
                    GoogleSignInError(model)
                }
            } else if (chosen == null) {
                IosEmpty(Icons.Outlined.Map, "Chưa có bản đồ", "Đăng nhập máy chủ Bá Nin để xem tờ 2 cấp mọi bộ của địa bàn. Hoặc lấy tờ bản đồ JSON "
                    + "trên kho Drive GTDD: đăng nhập bằng Gmail đã được chia sẻ địa bàn, chọn địa bàn và bộ. Các tờ tải về máy, xem được khi không có mạng.")
                Column(Modifier.fillMaxWidth().padding(horizontal = 32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Button({ nav.push(Screen.Pair) }) { Text("Đăng nhập máy chủ Bá Nin") }
                    TextButton(setup) { Text("Đăng nhập Google và chọn địa bàn trên Drive") }
                    GoogleSignInError(model)
                }
            } else {
                IosSection(footer = listOfNotNull(if (onServer) "máy chủ Bá Nin" else email, ui.lastSync?.let { "tải lúc $it" }).joinToString(" · ")) {
                    IosRow("${chosen.area.name} · ${chosen.set.name}", icon = Icons.Outlined.Map, iconTint = Accent, chevron = false, value = "${ui.index.size} tờ")
                    IosDivider(59.dp)
                    IosRow("Tải lại", titleColor = Accent, chevron = false,
                        onClick = if (ui.busy != null) null else if (onServer) ({ model.maps.sync() }) else resync)
                    IosDivider(16.dp)
                    if (onServer) {
                        IosRow("Đổi cách xem", titleColor = Accent, chevron = false, onClick = if (ui.busy == null) ({ nav.push(Screen.MapServerSetup) }) else null)
                    } else {
                        IosRow("Đổi địa bàn", titleColor = Accent, chevron = false, onClick = if (ui.busy == null) setup else null)
                        IosDivider(16.dp)
                        IosRow("Đổi Gmail", titleColor = Accent, chevron = false, onClick = { scope.launch { model.google.signOut() } })
                        if (paired) {
                            IosDivider(16.dp)
                            IosRow(if (asking) "Đang đọc bản đồ trên máy chủ…" else "Dùng bản đồ trên máy chủ Bá Nin (tờ 2 cấp)", titleColor = Accent,
                                chevron = false, onClick = if (ui.busy == null && !asking) useServer else null)
                        }
                    }
                }
            }
            ui.busy?.let { b ->
                Column(Modifier.padding(horizontal = 32.dp, vertical = 8.dp)) {
                    Text(b + (ui.progress?.let { (d, t) -> " $d/$t" } ?: ""), style = MaterialTheme.typography.bodySmall, color = ios.secondary)
                    val p = ui.progress
                    if (p != null && p.second > 0) LinearProgressIndicator({ p.first.toFloat() / p.second }, Modifier.fillMaxWidth())
                    else LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            }
            ui.error?.let { e ->
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(horizontal = 32.dp, vertical = 8.dp)) {
                    Text(e, color = Orange, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
                    IconButton({ model.maps.dismissError() }) { Icon(Icons.Outlined.Close, "Ẩn") }
                }
            }
        }
        if (query.isNotBlank()) {
            if (hits.isEmpty()) item { IosEmpty(Icons.Outlined.Search, "Không thấy", "Không có thửa nào khớp.") }
            else item {
                IosSection("${hits.size} thửa") {
                    hits.forEachIndexed { i, h ->
                        val file = ui.index.firstOrNull { MapSearch.sameSheet(it.sheet, h.sheet) }?.file ?: return@forEachIndexed
                        if (i > 0) IosDivider()
                        IosRow("Tờ ${h.sheet} · thửa ${h.number ?: "chưa số"}", subtitle = h.owner.ifEmpty { null },
                            onClick = { nav.push(Screen.MapSheet(file, h.number)) })
                    }
                }
            }
        } else if (ui.index.isNotEmpty()) {
            item { Text("Các tờ", style = MaterialTheme.typography.bodySmall, color = ios.secondary,
                modifier = Modifier.padding(start = 32.dp, top = 18.dp, bottom = 7.dp)) }
            itemsIndexed(ui.index, key = { _, it -> it.file }) { i, s ->
                val first = i == 0; val last = i == ui.index.lastIndex
                val shape = RoundedCornerShape(topStart = if (first) 10.dp else 0.dp, topEnd = if (first) 10.dp else 0.dp,
                    bottomStart = if (last) 10.dp else 0.dp, bottomEnd = if (last) 10.dp else 0.dp)
                Column(Modifier.padding(horizontal = 16.dp).clip(shape).background(ios.cell)) {
                    if (!first) IosDivider(59.dp)
                    IosRow("Tờ ${s.sheet}", subtitle = s.source.ifEmpty { null }, icon = Icons.Outlined.Map, iconTint = Accent,
                        value = "${counts[s.sheet] ?: 0} thửa", onClick = { nav.push(Screen.MapSheet(s.file, null)) })
                }
            }
        }
        item { TabBarSpacer() }
    }
}

/** Chọn địa bàn (thư mục có `ban_do/` mà Gmail này được chia sẻ) rồi chọn bộ. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MapSetupScreen(model: AppModel, nav: Nav) {
    var areas by remember { mutableStateOf<List<MapArea>?>(null) }
    var area by remember { mutableStateOf<MapArea?>(null) }
    var sets by remember { mutableStateOf<Pair<String?, List<MapSet>>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    // địa bàn đang làm (cấu hình Bá Nin) lên đầu danh sách
    val current = model.forms.currentAreaCode
    LaunchedEffect(Unit) { runCatching { model.maps.areas() }.onSuccess { l -> areas = l.sortedBy { it.path != current } }.onFailure { error = googleError(model, it) } }
    LaunchedEffect(area) {
        val a = area ?: return@LaunchedEffect
        sets = null
        runCatching { model.maps.sets(a) }.onSuccess { sets = it }.onFailure { error = googleError(model, it) }
    }
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text(if (area == null) "Chọn địa bàn" else "Chọn bộ bản đồ", style = MaterialTheme.typography.titleMedium, maxLines = 1) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ if (area != null) area = null else nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        LazyColumn(Modifier.weight(1f)) {
            error?.let { item { IosSection { IosRow(it, icon = Icons.Filled.Error, iconTint = Orange, chevron = false) } } }
            val a = area
            if (a == null) {
                val list = areas
                if (list == null && error == null) item { IosSection { LoadingRow("Đang tìm địa bàn trên Drive…") } }
                if (list != null && list.isEmpty()) item {
                    IosSection(footer = "Gmail ${model.google.email.value ?: "này"} chưa thấy địa bàn nào có thư mục ban_do (của mình hay được chia sẻ). " +
                        "Nhờ quản trị kho chia sẻ địa bàn cho Gmail này (trang Quản trị → Kho Drive), hoặc đăng nhập Gmail khác.") {
                        IosRow("Đăng nhập Gmail khác", titleColor = Accent, chevron = false, onClick = { scope.launch { model.google.signOut(); nav.pop() } })
                    }
                }
                if (!list.isNullOrEmpty()) item {
                    IosSection("Địa bàn") {
                        list.forEachIndexed { i, x ->
                            if (i > 0) IosDivider(59.dp)
                            IosRow(x.name, subtitle = x.path, icon = Icons.Outlined.Map, iconTint = Accent, onClick = { area = x },
                                trailing = if (x.path != null && x.path == current) ({ Chip("Đang làm", Accent) }) else null)
                        }
                    }
                }
            } else {
                val s = sets
                if (s == null && error == null) item { IosSection { LoadingRow("Đang đọc các bộ bản đồ…") } }
                if (s != null && s.second.isEmpty()) item { IosEmpty(Icons.Outlined.Map, "Chưa có bộ bản đồ", "Địa bàn này chưa có bộ bản đồ nào (ban_do/<bộ>/<tờ>.json).") }
                if (s != null && s.second.isNotEmpty()) item {
                    IosSection("Bộ bản đồ") {
                        s.second.forEachIndexed { i, x ->
                            if (i > 0) IosDivider()
                            IosRow(x.name, onClick = { model.maps.choose(a, x); nav.pop() },
                                trailing = if (x.code == s.first) ({ Chip("Bộ chính", Accent) }) else null)
                        }
                    }
                }
            }
            item { Spacer(Modifier.height(32.dp)) }
        }
    }
}

/** Cách xem bản đồ trên máy chủ Bá Nin: tờ 2 cấp (mọi bộ thuộc xã cũ) hay một bộ. Chọn xong thì tải về. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MapServerSetupScreen(model: AppModel, nav: Nav) {
    var list by remember { mutableStateOf<ServerMapList?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var picking by remember { mutableStateOf(false) }
    val ui by model.maps.ui.collectAsState()
    val current = ui.chosen?.set?.server
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { runCatching { model.maps.serverList() }.onSuccess { list = it }.onFailure { error = it.message ?: "Không đọc được bản đồ trên máy chủ" } }
    fun pick(v: ServerView) {
        if (picking) return
        picking = true
        scope.launch {
            runCatching { model.maps.serverList(v) }.onSuccess { model.maps.chooseServer(it); nav.pop() }
                .onFailure { error = it.message ?: "Không đọc được bản đồ trên máy chủ" }
            picking = false
        }
    }
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text("Cách xem bản đồ", style = MaterialTheme.typography.titleMedium, maxLines = 1) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        LazyColumn(Modifier.weight(1f)) {
            error?.let { item { IosSection { IosRow(it, icon = Icons.Filled.Error, iconTint = Orange, chevron = false) } } }
            val l = list
            if ((l == null && error == null) || picking) item { IosSection { LoadingRow(if (picking) "Đang đọc các tờ…" else "Đang đọc bản đồ trên máy chủ…") } }
            if (l != null && l.hasTwoLevel) item {
                IosSection("Tờ 2 cấp", "Số tờ sau sáp nhập, gồm mọi bộ của các xã cũ — như trang Bản đồ trên máy tính. Chủ đã ghép kết quả Bước 1.") {
                    IosRow("Tờ 2 cấp (mọi bộ)", icon = Icons.Outlined.Map, iconTint = Accent, onClick = { pick(ServerView.TWO_LEVEL) },
                        trailing = if (current?.twoLevel == true) ({ Chip("Đang xem", Accent) }) else null)
                }
            }
            val sets = l?.sets.orEmpty().filter { it.sheets > 0 }
            if (sets.isNotEmpty()) item {
                IosSection("Từng bộ", "Số tờ theo bản vẽ của bộ. Chỉ bộ chính ghép chủ Bước 1; bộ khác hiện chủ ghi trên bản vẽ.") {
                    sets.forEachIndexed { i, b ->
                        if (i > 0) IosDivider()
                        val viewing = current != null && !current.twoLevel && current.set == b.code
                        IosRow(b.name, subtitle = b.oldCommune.takeIf { it.isNotBlank() }?.let { "xã cũ $it" }, value = "${b.sheets} tờ",
                            onClick = { pick(ServerView(false, b.code)) },
                            trailing = when {
                                viewing -> ({ Chip("Đang xem", Accent) })
                                b.code == l?.main -> ({ Chip("Bộ chính", Accent) })
                                else -> null
                            })
                    }
                }
            }
            if (l != null && !l.hasTwoLevel && sets.isEmpty()) item { IosEmpty(Icons.Outlined.Map, "Chưa có bộ bản đồ", "Quản trị viên chưa đẩy bản đồ lên máy chủ.") }
            item { Spacer(Modifier.height(32.dp)) }
        }
    }
}

/** Bước thước tỉ lệ đẹp (1, 2, 5 × 10ⁿ mét). */
private fun niceLength(meters: Double): Double {
    val p = 10.0.pow(kotlin.math.floor(kotlin.math.log10(meters)))
    return listOf(1.0, 2.0, 5.0, 10.0).map { it * p }.last { it <= meters }
}

private fun fmt(v: Double, digits: Int) = String.format(Locale("vi", "VN"), "%,.${digits}f", v)

/**
 * Một tờ: ranh thửa (bắc lên trên) chồng lên lớp nền vệ tinh / đường phố như trang Bản đồ trên máy tính (khi tờ có WGS84), kéo / chụm để
 * di / phóng, chạm thửa xem thông tin. Thửa tô màu trạng thái Bước 1 khi tờ tải từ máy chủ. Ảnh nền cần mạng; mất mạng vẫn vẽ thửa.
 */
@Composable
fun MapSheetScreen(model: AppModel, file: String, highlight: Int?, nav: Nav) {
    // mở tờ khác từ kết quả tìm (thay màn trên cùng): trạng thái (thửa chọn, khung nhìn, ô tìm) làm mới theo tờ
    androidx.compose.runtime.key(file, highlight) { SheetView(model, file, highlight, nav) }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SheetView(model: AppModel, file: String, highlight: Int?, nav: Nav) {
    var sheet by remember { mutableStateOf<MapSheet?>(null) }
    var failed by remember { mutableStateOf(false) }
    LaunchedEffect(file) { sheet = model.maps.sheet(file); failed = sheet == null }
    var selected by remember { mutableStateOf<MapParcel?>(null) }
    var query by remember { mutableStateOf("") }
    var size by remember { mutableStateOf(IntSize.Zero) }
    var scale by remember { mutableFloatStateOf(0f) }
    var offset by remember { mutableStateOf(Offset.Zero) }
    var showVertices by remember { mutableStateOf(false) }
    var basemapMenu by remember { mutableStateOf(false) }
    val context = rememberContext()
    val density = context.resources.displayMetrics.density
    val base by model.maps.basemap.collectAsState()
    val tileVersion by model.maps.tiles.version.collectAsState()
    val offline by model.maps.tiles.offline.collectAsState()
    val showOwner by model.maps.showOwner.collectAsState()
    val index = model.maps.ui.collectAsState().value.index

    val s = sheet
    val plane = remember(s) { s?.let(::MapPlane) }
    val box = plane?.box
    val showBase = plane?.mercator == true && base.url.isNotEmpty()
    val onImagery = showBase && base.satellite
    // mặt phẳng (bắc, đông) → cục bộ (u Đông, v xuống Nam) rồi màn hình
    fun toScreen(x: Double, y: Double) = Offset(((y - box!!.minY) * scale + offset.x).toFloat(), ((box.maxX - x) * scale + offset.y).toFloat())
    // khung vừa phóng tới: khung nhìn đổi cỡ (bàn phím đóng, thẻ thửa hiện / ẩn) thì phóng lại cho vừa — tới khi người dùng tự kéo / chụm
    var fitted by remember { mutableStateOf<Pair<MapBox, Double>?>(null) }
    fun fit(target: MapBox, margin: Double) {
        fitted = target to margin
        if (size.width == 0 || box == null) return
        val w = max(target.width, 1e-6); val h = max(target.height, 1e-6)
        val k = min(size.width / w, size.height / h) / margin
        scale = k.toFloat()
        offset = Offset((size.width / 2 - ((target.minY + target.maxY) / 2 - box.minY) * k).toFloat(), (size.height / 2 - (box.maxX - (target.minX + target.maxX) / 2) * k).toFloat())
    }
    fun focus(p: MapParcel) {
        selected = p
        val i = s?.parcels?.indexOf(p) ?: -1
        val pl = plane ?: return
        if (i < 0) return
        pl.boxOf(i)?.let { b -> val m = 15 / pl.metersPerUnit; fit(MapBox(b.minX - m, b.minY - m, b.maxX + m, b.maxY + m), 1.0) }
    }
    LaunchedEffect(size) { fitted?.let { (t, m) -> if (scale != 0f) fit(t, m) } }
    LaunchedEffect(s, size) {
        if (s == null || box == null || size.width == 0 || scale != 0f) return@LaunchedEffect
        fit(box, 1.05)
        highlight?.let { n -> s.parcels.firstOrNull { it.number == n }?.let(::focus) }
    }
    val paths = remember(plane) {
        if (plane == null || box == null) emptyList() else plane.sheet.parcels.indices.map { i ->
            val r = plane.ringOf(i)
            Path().apply {
                for (k in 0 until r.size / 2) {
                    val u = (r[2 * k + 1] - box.minY).toFloat(); val v = (box.maxX - r[2 * k]).toFloat()
                    if (k == 0) moveTo(u, v) else lineTo(u, v)
                }
                close()
            }
        }
    }
    // màu trạng thái Bước 1 (tờ của máy chủ), như trang trên máy tính: tô 35 %, viền trắng trên ảnh vệ tinh
    val fills = remember(s) { s?.parcels?.map { p -> p.color.takeIf { it.isNotEmpty() }?.let { runCatching { Color(android.graphics.Color.parseColor(it)) }.getOrNull() } }.orEmpty() }
    val label = remember { android.graphics.Paint().apply { isAntiAlias = true; textAlign = android.graphics.Paint.Align.CENTER } }
    val small = remember { android.graphics.Paint().apply { isAntiAlias = true; textAlign = android.graphics.Paint.Align.CENTER } }

    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text("Tờ ${s?.label?.ifEmpty { null } ?: s?.sheet ?: file.removeSuffix(".json")}", style = MaterialTheme.typography.titleMedium,
            maxLines = 1) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } },
            )
        // ô tìm như trang Bản đồ web: số thửa (tờ này), tờ_thửa (3_11, "tờ 3 thửa 11" — mở tờ đó), tên chủ (mọi tờ đã tải)
        val q = remember(query) { MapSearch.parse(query) }
        val hits = remember(query, index, s) {
            if (s == null || q == null || (q is MapSearch.Query.Parcel && (q.sheet == null || MapSearch.sameSheet(q.sheet, s.sheet)))) emptyList()
            else MapSearch.search(index, query, s.sheet, 100)
        }
        fun open(h: MapSearch.Hit) {
            if (s != null && MapSearch.sameSheet(h.sheet, s.sheet)) {
                s.parcels.firstOrNull { it.number == h.number && it.owner == h.owner }?.let(::focus) ?: s.parcels.firstOrNull { it.number == h.number }?.let(::focus)
                query = ""
            } else index.firstOrNull { MapSearch.sameSheet(it.sheet, h.sheet) }?.let { nav.replaceTop(Screen.MapSheet(it.file, h.number)) }
        }
        LaunchedEffect(q, s) {
            if (s != null && q is MapSearch.Query.Parcel && (q.sheet == null || MapSearch.sameSheet(q.sheet, s.sheet)))
                s.parcels.firstOrNull { it.number == q.number }?.let(::focus)
        }
        IosSearchField(query, { query = it }, "Thửa, tờ_thửa (3_11) hoặc tên chủ", Modifier.padding(horizontal = 16.dp).padding(bottom = 6.dp))
        if (failed) Text("Không đọc được tờ này — bấm Tải lại ở tab Bản đồ.", color = Orange, modifier = Modifier.padding(16.dp))
        if (s != null && s.error.isNotEmpty()) Text(s.error, color = Orange, modifier = Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall)
        val accent = Accent
        Box(Modifier.weight(1f).fillMaxWidth().clipToBounds().background(if (onImagery) Color(0xFF2B2B2B) else Color.White).onSizeChanged { size = it }) {
            Canvas(Modifier.fillMaxSize()
                .pointerInput(s) {
                    detectTransformGestures { centroid, pan, zoom, _ ->
                        if (scale == 0f) return@detectTransformGestures
                        fitted = null
                        val next = (scale * zoom).coerceIn(1e-4f, 2000f)
                        offset = centroid - (centroid - offset) * (next / scale) + pan
                        scale = next
                    }
                }
                .pointerInput(s) {
                    detectTapGestures(
                        onTap = { pt ->
                            if (plane == null || box == null || scale == 0f) return@detectTapGestures
                            val x = box.maxX - (pt.y - offset.y) / scale; val y = box.minY + (pt.x - offset.x) / scale
                            selected = plane.parcelAt(x, y); showVertices = false
                        },
                        onDoubleTap = { pt -> fitted = null; offset = pt - (pt - offset) * 2f; scale *= 2f })
                }) {
                if (s == null || plane == null || box == null || scale == 0f) return@Canvas
                if (showBase) drawBasemap(model.maps.tiles, base, box, scale, offset, density, tileVersion)
                withTransform({ translate(offset.x, offset.y); scale(scale, scale, Offset.Zero) }) {
                    s.parcels.forEachIndexed { i, p ->
                        val fill = fills.getOrNull(i)
                        if (p === selected) drawPath(paths[i], accent.copy(alpha = 0.3f))
                        else if (fill != null) drawPath(paths[i], fill.copy(alpha = 0.35f))
                        else if (p.number == null) drawPath(paths[i], Color(0x0F64748B))
                    }
                    val edge = if (onImagery) Color.White else Color(0xFF334155)
                    val w = if (showBase) 1.2f * density / scale else 0f
                    for (pth in paths) drawPath(pth, edge, style = Stroke(width = w))
                    selected?.let { sp -> s.parcels.indexOf(sp).takeIf { it >= 0 }?.let { drawPath(paths[it], accent, style = Stroke(width = 2.5f * density / scale)) } }
                }
                // nhãn thửa: số thửa, tên chủ (công tắc Tên chủ, chữ nhỏ như web; chật thì viết tắt, không vừa thì bỏ), loại đất — chỉ khi
                // thửa đủ lớn trên màn hình (thu nhỏ xa thì không ghi, khỏi chồng chữ); trên ảnh vệ tinh chữ trắng có bóng
                val ink = if (onImagery) android.graphics.Color.WHITE else android.graphics.Color.rgb(30, 41, 59)
                for (pt in listOf(label, small)) {
                    pt.color = ink
                    if (onImagery) pt.setShadowLayer(3 * density, 0f, 0f, android.graphics.Color.BLACK) else pt.clearShadowLayer()
                }
                label.textSize = 11 * density
                small.textSize = 9.5f * density
                val minSide = 26 * density
                val canvas = drawContext.canvas.nativeCanvas
                val ts = label.textSize
                fun box(t: String, pt: android.graphics.Paint, x: Float, y: Float) = pt.measureText(t).let { w ->
                    android.graphics.RectF(x - w / 2, y - pt.textSize * 0.8f, x + w / 2, y + pt.textSize * 0.25f) }
                class Lbl(val p: MapParcel, val c: Offset, val side: Float, val width: Float) {
                    var lines = emptyList<Triple<String, android.graphics.Paint, android.graphics.RectF>>()
                }
                val shown = s.parcels.indices.mapNotNull { i ->
                    val p = s.parcels[i]
                    if (p.number == null) return@mapNotNull null
                    val b = plane.boxOf(i) ?: return@mapNotNull null
                    val side = (min(b.width, b.height) * scale).toFloat()
                    if (side < minSide) return@mapNotNull null
                    val (cx, cy) = plane.centerOf(i)
                    val c = toScreen(cx, cy)
                    if (c.x < -50 || c.y < -50 || c.x > size.width + 50 || c.y > size.height + 50) return@mapNotNull null
                    Lbl(p, c, side, (b.width * scale).toFloat()).also { it.lines = listOf(Triple(p.number.toString(), label, box(p.number.toString(), label, c.x, c.y + ts / 3))) }
                }
                // tên chủ / loại đất: thửa lớn trước; dòng nào đè lên nhãn đã đặt (số thửa thửa khác, tên chủ khác) thì bỏ — khỏi chồng chữ
                val placed = ArrayList<android.graphics.RectF>()
                for (l in shown.sortedByDescending { it.side }) {
                    val owner = if (showOwner && l.side >= minSide * 1.5f) OwnerLabel.fit(l.p.owner, l.width * 0.92f) { small.measureText(it) } else null
                    val code = l.p.landCode.takeIf { it.isNotEmpty() && l.side > minSide * (if (owner != null) 2.6f else 2f) }
                    val extra = listOfNotNull(owner?.let { it to small }, code?.let { it to label })
                    if (extra.isEmpty()) continue
                    var y = l.c.y - extra.size * ts * 0.6f + ts / 3
                    val lines = mutableListOf(Triple(l.p.number.toString(), label, box(l.p.number.toString(), label, l.c.x, y)))
                    for ((t, pt) in extra) { y += ts * 1.15f; lines += Triple(t, pt, box(t, pt, l.c.x, y)) }
                    val others = shown.filter { it !== l }.map { it.lines.first().third }
                    val ok = lines.drop(1).all { (_, _, r) -> others.none { android.graphics.RectF.intersects(it, r) } && placed.none { android.graphics.RectF.intersects(it, r) } }
                    if (ok) { l.lines = lines; lines.drop(1).forEach { placed += it.third } }
                }
                for (l in shown) {
                    label.isFakeBoldText = l.p === selected
                    for ((t, pt, r) in l.lines) canvas.drawText(t, l.c.x, r.bottom - pt.textSize * 0.25f, pt)
                }
                // thước tỉ lệ (mặt phẳng Mercator phóng 1/cos(vĩ độ): đổi ra mét thật)
                val k = plane.metersPerUnit
                val meters = niceLength(120 * density * k / scale.toDouble())
                val len = (meters * scale / k).toFloat()
                val y0 = size.height - 18 * density; val x0 = 16 * density
                drawLine(if (onImagery) Color.White else Color.Black, Offset(x0, y0), Offset(x0 + len, y0), strokeWidth = 2 * density)
                label.isFakeBoldText = false
                drawContext.canvas.nativeCanvas.drawText("${fmt(meters, 0)} m", x0 + len / 2, y0 - 5 * density, label)
            }
            if (box != null) TextButton({ fit(box, 1.05) }, Modifier.align(Alignment.TopEnd).padding(4.dp).clip(RoundedCornerShape(10.dp))
                .background(Color.White.copy(alpha = 0.85f))) { Text("Cả tờ") }
            Row(Modifier.align(Alignment.TopStart).padding(4.dp).clip(RoundedCornerShape(10.dp)).background(Color.White.copy(alpha = 0.85f)),
                verticalAlignment = Alignment.CenterVertically) {
                if (plane?.mercator == true) Box {
                    TextButton({ basemapMenu = true }) {
                        Icon(Icons.Outlined.Layers, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text(base.name, maxLines = 1)
                    }
                    DropdownMenu(basemapMenu, { basemapMenu = false }) {
                        Basemap.ALL.forEach { b ->
                            DropdownMenuItem(text = { Text(b.name) }, onClick = { model.maps.setBasemap(b); basemapMenu = false },
                                trailingIcon = if (b == base) ({ Icon(Icons.Filled.Check, "Đang dùng", tint = Accent) }) else null)
                        }
                    }
                }
                // công tắc Tên chủ: ghi tên chủ dưới số thửa (như ô "tên chủ" của bảng cài đặt trên web), nhớ trên máy
                TextButton({ model.maps.setShowOwner(!showOwner) }) {
                    Icon(if (showOwner) Icons.Filled.CheckBox else Icons.Outlined.CheckBoxOutlineBlank, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp)); Text("Tên chủ", maxLines = 1)
                }
            }
            // kết quả tìm (tên chủ / tờ khác): bấm để mở tờ, phóng tới thửa, chọn thửa
            if (query.isNotBlank() && (hits.isNotEmpty() || q is MapSearch.Query.Name)) Surface(Modifier.align(Alignment.TopCenter).padding(horizontal = 12.dp)
                .padding(top = 44.dp).heightIn(max = 300.dp), shape = RoundedCornerShape(10.dp), tonalElevation = 3.dp, shadowElevation = 4.dp) {
                LazyColumn {
                    if (hits.isEmpty()) item { Text("Không thấy thửa nào khớp", Modifier.padding(14.dp), color = ios.secondary) }
                    else item { Text("${hits.size}${if (hits.size >= 100) "+" else ""} thửa", Modifier.padding(start = 14.dp, top = 8.dp),
                        style = MaterialTheme.typography.labelMedium, color = ios.secondary) }
                    items(hits) { h ->
                        IosRow("Tờ ${h.sheet} · thửa ${h.number ?: "chưa số"}", subtitle = h.owner.ifEmpty { null }, onClick = { open(h) })
                    }
                }
            }
            if (showBase) Column(Modifier.align(Alignment.BottomEnd).padding(6.dp), horizontalAlignment = Alignment.End) {
                if (offline) Text("Không tải được ảnh nền — kiểm mạng", color = Orange, style = MaterialTheme.typography.labelSmall,
                    modifier = Modifier.background(Color.White.copy(alpha = 0.85f)).padding(horizontal = 4.dp))
                Text(base.credit, style = MaterialTheme.typography.labelSmall, color = Color.Black,
                    modifier = Modifier.background(Color.White.copy(alpha = 0.7f)).padding(horizontal = 4.dp))
            }
        }
        selected?.let { p -> ParcelPanel(context, s!!.sheet, p, showVertices, { showVertices = !showVertices }) { selected = null } }
    }
}

/**
 * Ô ảnh nền phủ màn hình ở mức hợp với độ phóng; ô chưa tải thì tạm vẽ phần tương ứng của ô cấp trên đã có (tối đa 4 cấp) cho đỡ trống
 * khi phóng. `version` chỉ để vẽ lại khi có ô mới.
 */
private fun DrawScope.drawBasemap(tiles: TileLoader, base: Basemap, box: MapBox, scale: Float, offset: Offset, density: Float, version: Int) {
    if (version < 0) return
    val view = MapBox(box.maxX - (size.height - offset.y) / scale, box.minY - offset.x / scale, box.maxX + offset.y / scale,
        box.minY + (size.width - offset.x) / scale)
    val z = WebMercator.zoom(scale.toDouble(), density, base.native)
    val list = WebMercator.tiles(view, z)
    tiles.want(list.map { base.tileUrl(it.z, it.x, it.y) })
    for (t in list) {
        val tb = t.box
        val left = floor((tb.minY - box.minY) * scale + offset.x).toInt(); val top = floor((box.maxX - tb.maxX) * scale + offset.y).toInt()
        val right = ceil((tb.maxY - box.minY) * scale + offset.x).toInt(); val bottom = ceil((box.maxX - tb.minX) * scale + offset.y).toInt()
        val dstOff = IntOffset(left, top); val dstSize = IntSize(right - left, bottom - top)
        var img = tiles.cached(base.tileUrl(t.z, t.x, t.y))
        if (img != null) { drawImage(img, dstOffset = dstOff, dstSize = dstSize, filterQuality = FilterQuality.Low); continue }
        var up = t; var k = 0
        while (img == null && k < 4 && up.z > 0) { up = up.parent; k++; img = tiles.cached(base.tileUrl(up.z, up.x, up.y)) }
        if (img == null) continue
        val part = WebMercator.TILE shr k
        if (part < 1) continue
        val sx = (t.x - (up.x shl k)) * part; val sy = (t.y - (up.y shl k)) * part
        drawImage(img, IntOffset(sx, sy), IntSize(part, part), dstOff, dstSize, filterQuality = FilterQuality.Low)
    }
}

@Composable
private fun ParcelPanel(context: Context, sheet: String, p: MapParcel, vertices: Boolean, toggle: () -> Unit, close: () -> Unit) {
    Surface(tonalElevation = 3.dp) {
        Column(Modifier.fillMaxWidth().heightIn(max = 340.dp).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Thửa ${p.number ?: "chưa có số"} · tờ $sheet", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                IconButton(close) { Icon(Icons.Outlined.Close, "Đóng") }
            }
            if (p.landCode.isNotEmpty()) Text("Loại đất: ${p.landCode}")
            Text(buildString {
                append("Diện tích: ")
                append(p.area?.let { "${fmt(it, 1)} m²" } ?: "chưa có nhãn")
                if (p.area == null || p.areaDiffers) append(" · theo ranh ${fmt(p.computedArea, 1)} m²")
            })
            // tờ của máy chủ: chủ đã ghép Bước 1 + quy chủ, kèm chủ trên bản vẽ khi khác; tờ của Drive: chủ trên bản vẽ
            if (p.mapOwner == null) { if (p.owner.isNotEmpty()) Text("Chủ trên bản đồ: ${p.owner}") }
            else {
                if (p.owner.isNotEmpty()) Text("Chủ: ${p.owner}")
                if (p.mapOwner.isNotEmpty() && p.mapOwner != p.owner) Text("Chủ trên bản đồ: ${p.mapOwner}", style = MaterialTheme.typography.bodySmall)
            }
            if (p.address.isNotEmpty()) Text("Địa chỉ: ${p.address}")
            if (p.otherNumber.isNotEmpty()) Text("Số khác: ${p.otherNumber}", style = MaterialTheme.typography.bodySmall)
            if (p.note.isNotEmpty()) Text("Ghi chú: ${p.note}", style = MaterialTheme.typography.bodySmall)
            if (p.warning.isNotEmpty()) Text(p.warning, style = MaterialTheme.typography.bodySmall, color = Orange)
            val list = p.vertices()
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(toggle) { Text(if (vertices) "Ẩn toạ độ đỉnh" else "Toạ độ đỉnh (${list.size})") }
                TextButton({
                    val tsv = "STT\tX (m)\tY (m)\tCạnh (m)\n" + list.mapIndexed { i, (x, y, d) ->
                        "${i + 1}\t${fmt(x, 3).replace(".", "")}\t${fmt(y, 3).replace(".", "")}\t${fmt(d, 2)}" }.joinToString("\n")
                    (context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Toạ độ thửa", tsv))
                }) { Text("Chép toạ độ") }
            }
            if (vertices) list.forEachIndexed { i, (x, y, d) ->
                Text("${i + 1}.  X ${fmt(x, 3)}   Y ${fmt(y, 3)}   cạnh ${fmt(d, 2)} m", style = MaterialTheme.typography.bodySmall)
            }
            Spacer(Modifier.padding(4.dp))
        }
    }
}
