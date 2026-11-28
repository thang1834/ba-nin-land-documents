//! `kho_drive dong-bo` (timer banin-kho-drive): đưa tệp chưa có dấu lên Drive (6 tệp một lúc), dọn tệp của việc đã xong, dọn bộ đệm
//! quá trần — như `trung_tam/kho_drive.dong_bo`.

use std::collections::{HashMap, HashSet};
use std::io::Write;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

use cau_hinh::json::{J, Tu};
use futures_util::stream::{self, StreamExt};
use google::NguonToken;
use google::drive::Drive;
use serde_json::json;

use crate::he_thong::{LoiBuoc, chu, thu_muc_kho};
use crate::kho::{Kho, TepDia, tep_tren_dia};

pub const SO_LUONG: usize = 6;
pub const GIU_GAN_GIAY: f64 = 24.0 * 3600.0;
const CON_LAI: f64 = 0.9;

fn bay_gio() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
}

fn in_ra(s: &str) {
    let mut o = std::io::stdout().lock();
    let _ = writeln!(o, "{s}");
    let _ = o.flush();
}

/// (đã có sẵn trên Drive, vừa tải lên, số byte, [lỗi]) — `kho_drive.dua_len`.
async fn dua_len<T: NguonToken>(kho: &Kho, dr: &Drive<T>, can: &[String]) -> Result<(u64, u64, u64, Vec<String>), LoiBuoc> {
    if can.is_empty() {
        return Ok((0, 0, 0, Vec::new()));
    }
    let tm = thu_muc_kho(dr).await?;
    let mut tren_drive: HashMap<String, String> = HashMap::new();
    for f in dr
        .files_list(&format!("'{tm}' in parents and trashed = false"), "id,name,sha256Checksum", None)
        .await?
    {
        let ten = chu(&f, "name");
        if f.get("sha256Checksum").and_then(|v| v.as_str()) == Some(ten) {
            tren_drive.entry(ten.to_string()).or_insert_with(|| chu(&f, "id").to_string());
        }
    }
    let mut co_san = 0;
    let mut phai_tai = Vec::new();
    for sha in can {
        match tren_drive.get(sha) {
            Some(id) => {
                kho.ghi_dau(sha, id)?;
                co_san += 1;
            }
            None => phai_tai.push(sha.clone()),
        }
    }

    // (số byte, lỗi của tệp) hay lỗi dừng cả lượt (ghi dấu hỏng — bản Python: ngoài khối try của từng tệp)
    let mot = |sha: String| {
        let tm = tm.clone();
        async move {
            let p = kho.duong(&sha);
            let meta = json!({"name": sha, "parents": [tm], "properties": {"loai": "kho_tep"}});
            let f = match dr.tai_len(&p, &meta, "application/octet-stream", "id,sha256Checksum").await {
                Ok(f) => f,
                Err(e) if e.la_khong_co_tep() => return Ok((0, None)),
                Err(e) => return Ok((0, Some(format!("{}…: {e}", &sha[..12])))),
            };
            if f.get("sha256Checksum").and_then(|v| v.as_str()) != Some(sha.as_str()) {
                return Ok((0, Some(format!("{}…: Drive nhận lệch nội dung (tệp trên đĩa hỏng?)", &sha[..12]))));
            }
            kho.ghi_dau(&sha, chu(&f, "id"))?;
            let co = std::fs::metadata(&p).map_err(|e| cau_hinh::Loi::Tep(p.clone(), e))?.len();
            Ok::<_, LoiBuoc>((co, None))
        }
    };
    let tong_tai = phai_tai.len();
    let mut ket_qua = stream::iter(phai_tai).map(mot).buffered(SO_LUONG);
    let (mut tong, mut loi, mut xong) = (0u64, Vec::new(), 0u64);
    while let Some(kq) = ket_qua.next().await {
        let (n, l) = kq?;
        tong += n;
        match l {
            Some(l) => loi.push(l),
            None => xong += 1,
        }
        if xong != 0 && xong % 200 == 0 {
            in_ra(&format!("kho Drive: {xong}/{tong_tai} tệp, {:.0} MB", tong as f64 / 1e6));
        }
    }
    Ok((co_san, xong, tong, loi))
}

/// Bộ đệm quá trần → xóa tệp đã có dấu, lâu không dùng nhất trước, tới khi còn 90 % trần → (số tệp, số byte, tổng còn).
fn don_bo_dem(kho: &Kho, tren_dia: &[TepDia], tran_byte: f64) -> Result<(u64, u64, u64), LoiBuoc> {
    let mut tong: u64 = tren_dia.iter().map(|t| t.co).sum();
    if tran_byte <= 0.0 || tong as f64 <= tran_byte {
        return Ok((0, 0, tong));
    }
    let bay_gio = bay_gio();
    let dich = tran_byte * CON_LAI;
    let mut xep: Vec<&TepDia> = tren_dia.iter().collect();
    xep.sort_by(|a, b| a.gio.total_cmp(&b.gio));
    let (mut so, mut byte) = (0, 0);
    for t in xep {
        if tong as f64 <= dich {
            break;
        }
        if bay_gio - t.gio < GIU_GAN_GIAY || !kho.co_dau(&t.sha) {
            continue;
        }
        if !xoa(kho, &t.sha)? {
            continue;
        }
        tong -= t.co;
        so += 1;
        byte += t.co;
    }
    Ok((so, byte, tong))
}

/// Xóa tệp khỏi đĩa → false khi nó đã không còn (FileNotFoundError: bỏ qua); lỗi khác dừng lượt như bản Python.
fn xoa(kho: &Kho, sha: &str) -> Result<bool, LoiBuoc> {
    let p = kho.duong(sha);
    match std::fs::remove_file(&p) {
        Ok(()) => Ok(true),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(cau_hinh::Loi::Tep(p, e).into()),
    }
}

/// Xóa tệp đã lên Drive, không thuộc việc còn dở, không ai mở trong 24 giờ → (số tệp, số byte, còn lại). Có thư mục `.ban_sao`
/// (máy quản trị kéo bản sao thứ hai — KT-7): tệp máy quản trị chưa nhận cũng giữ.
fn don_da_xong(kho: &Kho, tren_dia: Vec<TepDia>, giu: &HashSet<String>) -> Result<(u64, u64, Vec<TepDia>), LoiBuoc> {
    let bay_gio = bay_gio();
    let cho_keo = kho.giu_cho_ban_sao();
    let (mut con, mut so, mut byte) = (Vec::new(), 0, 0);
    for t in tren_dia {
        if giu.contains(&t.sha) || bay_gio - t.gio < GIU_GAN_GIAY || !kho.co_dau(&t.sha) || (cho_keo && !kho.da_keo(&t.sha)) {
            con.push(t);
            continue;
        }
        if !xoa(kho, &t.sha)? {
            continue;
        }
        so += 1;
        byte += t.co;
    }
    Ok((so, byte, con))
}

/// `kho_drive.dong_bo` → dict kết quả, hay lỗi dừng lượt (bản Python: `{'loi': [...]}` do main dựng).
pub async fn dong_bo<T: NguonToken>(kho: &Kho, dr: &Drive<T>, tran_byte: f64, giu: Option<&HashSet<String>>) -> Result<Tu, LoiBuoc> {
    let bat_dau = Instant::now();
    let tren_dia = tep_tren_dia(kho)?;
    let mut can: Vec<String> = tren_dia.iter().filter(|t| !kho.co_dau(&t.sha)).map(|t| t.sha.clone()).collect();
    can.sort();
    let (co_san, tai_len, so_byte, loi) = dua_len(kho, dr, &can).await?;
    let mut tren_dia = tep_tren_dia(kho)?;
    let (mut xoa_xong, mut byte_xong) = (0, 0);
    if let Some(giu) = giu {
        let (a, b, con) = don_da_xong(kho, tren_dia, giu)?;
        (xoa_xong, byte_xong, tren_dia) = (a, b, con);
    }
    let (xoa, byte_xoa, con) = don_bo_dem(kho, &tren_dia, tran_byte)?;
    let can_giu = giu.map(|g| tren_dia.iter().filter(|t| g.contains(&t.sha)).count());
    let giay = (bat_dau.elapsed().as_secs_f64() * 10.0).round() / 10.0;
    let mut kq = Tu::default();
    kq.dat("tren_dia", (tren_dia.len() as i64) - (xoa as i64));
    kq.dat("byte_tren_dia", con as i64);
    kq.dat("chua_len", can.len());
    kq.dat("co_san_tren_drive", co_san as i64);
    kq.dat("tai_len", tai_len as i64);
    kq.dat("byte_tai_len", so_byte as i64);
    kq.dat("can_giu", can_giu);
    kq.dat("xoa_da_xong", xoa_xong as i64);
    kq.dat("byte_xoa_da_xong", byte_xong as i64);
    kq.dat("xoa_khoi_dia", xoa as i64);
    kq.dat("byte_xoa", byte_xoa as i64);
    kq.dat("loi", J::Ds(loi.into_iter().map(J::Chu).collect()));
    kq.dat("giay", J::Thuc(giay));
    Ok(kq)
}
