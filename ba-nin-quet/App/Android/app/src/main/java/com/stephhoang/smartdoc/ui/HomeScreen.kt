package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.ExportCheck
import com.stephhoang.smartdoc.core.Naming
import java.time.LocalDate
import kotlinx.coroutines.launch

@Composable
fun HomeScreen(model: AppModel, nav: Nav) {
    val batches by model.batches.collectAsState()
    val scan = batches.filter { it.kind == null }.sortedByDescending { Naming.batchDate(it.name) ?: LocalDate.MIN }
    var query by rememberSaveable { mutableStateOf("") }
    val q = query.trim().uppercase().replace(" ", "")
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    val picker = rememberImagePicker { uris ->
        scope.launch {
            val t = model.importImages(com.stephhoang.smartdoc.CaptureTarget(null, null, com.stephhoang.smartdoc.core.DocumentKind.GCN), uris)
            if (t.batchId != null && t.caseId != null) nav.push(Screen.Case(t.batchId, t.caseId))
        }
    }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Text("Bá Nin Quét", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold)
            Text("Hôm nay ${Naming.batchName(LocalDate.now())}", color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(8.dp))
            OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true,
                placeholder = { Text("Tìm theo số seri trên mọi ngày") })
            val banin by model.banin.ui.collectAsState()
            Row(verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.material3.TextButton({ picker.pickImages() }) { Text("Nhập ảnh GCN") }
                if (banin.settings.paired) androidx.compose.material3.TextButton({ nav.push(Screen.Supplement) }) { Text("Chụp bổ sung (Bá Nin)") }
            }
            if (banin.settings.paired && banin.settings.autoSend)
                Text("Tự gửi về Bá Nin · thôn ${banin.settings.village ?: "chưa chọn"}" + (if (banin.status.isNotEmpty()) " · ${banin.status}" else ""),
                    style = MaterialTheme.typography.bodySmall, color = if (banin.status.startsWith("Đang")) Accent else if (banin.status.isEmpty()) Green else Orange)
        }
        if (q.isNotEmpty()) {
            val hits = scan.flatMap { b -> b.cases.filter { c -> (c.serial ?: c.suggestion)?.compact?.contains(q) == true }.map { b to it } }
            if (hits.isEmpty()) item { Text("Không thấy hồ sơ nào", color = MaterialTheme.colorScheme.onSurfaceVariant) }
            items(hits, key = { it.second.id }) { (b, c) ->
                Card(Modifier.fillMaxWidth().clickable { nav.push(Screen.Case(b.id, c.id)) }) {
                    Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(c.displayName, fontWeight = FontWeight.Medium)
                            Text("Lô ${b.name}", style = MaterialTheme.typography.bodySmall)
                        }
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
                    }
                }
            }
        } else {
            if (scan.isEmpty()) item {
                Text("Chưa có lô nào. Bấm Quét sổ để chụp hồ sơ đầu tiên của hôm nay.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 24.dp))
            }
            items(scan, key = { it.id }) { b -> LotRow(b) { nav.push(Screen.Lot(b.id)) } }
        }
        item { Spacer(Modifier.height(72.dp)) }
    }
}

@Composable
private fun LotRow(b: Batch, onClick: () -> Unit) {
    val check = ExportCheck.check(b)
    val cases = b.cases.count { it.gcnPages.isNotEmpty() || it.gtPages.isNotEmpty() }
    Card(Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(b.name, style = MaterialTheme.typography.titleMedium)
                Text("$cases hồ sơ", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            when {
                cases == 0 -> {}
                check.blockers.isNotEmpty() -> Chip("${check.blockers.size} cần xử lý", Orange)
                b.exportedRevision == b.revision -> Chip("Đã xuất", Green)
                else -> Chip("Sẵn sàng", Accent)
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
        }
    }
}
