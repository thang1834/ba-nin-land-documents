//! Sổ theo dõi trên file (`2_gcn_tracker.danh_dau_da_thu`, `mo_so`, `luu_so`): nạp sheet THEO DÕI / HỒ SƠ OCR thành bảng ô như
//! `openpyxl.load_workbook`, đánh dấu bằng `buoc_2::so_bang`, rồi chỉ ghi lại các ô đổi bằng crate `xlsx` (phần khác của file giữ
//! nguyên); sao lưu theo_doi/sao_luu/ trước khi ghi, ghi qua file tạm + đổi tên, sổ bị ghi ở nơi khác giữa chừng thì nạp lại (3 lần).

use std::fs;
use std::io;
use std::path::Path;
use std::time::SystemTime;

use buoc_2::cot::{OCR_SHEET, TRACKER_SHEET};
use buoc_2::danh_dau::{KqDanhDau, ThamSo};
use buoc_2::ghi::{Chon, SheetRa, Vung as VungB2};
use buoc_2::o::O;
use cau_hinh::don_sao_luu;
use chrono::Local;
use xlsx::{Doi, GiaTri, So};

use crate::nhuong::SoGhi;

/// Lỗi như bản Python ném ra khỏi `danh_dau_da_thu`.
#[derive(Debug)]
pub enum LoiSo {
    /// PermissionError (sổ đang mở trong Excel)
    Quyen,
    /// SoDaDoi sau 3 lần
    DaDoi,
    /// SoCauTrucCu(câu)
    CauTrucCu(String),
    /// KeyError: `str(e)`
    KeyError(String),
    /// Bản Rust không chắc làm trùng: nhường bản Python
    KhongChac(String),
}

fn khong_chac<T>(s: impl Into<String>) -> Result<T, LoiSo> {
    Err(LoiSo::KhongChac(s.into()))
}

/// `dau_so`: (giờ sửa, cỡ) của file; chưa có → None
fn dau_so(p: &Path) -> Option<(SystemTime, u64)> {
    fs::metadata(p)
        .ok()
        .map(|m| (m.modified().unwrap_or(SystemTime::UNIX_EPOCH), m.len()))
}

/// Ô như openpyxl (không data_only) đọc.
fn o_cua(v: GiaTri) -> Result<O, LoiSo> {
    Ok(match v {
        GiaTri::Rong => O::Trong,
        GiaTri::Chu(s) | GiaTri::CongThuc(s) => O::Chu(s),
        GiaTri::Loi(s) => O::Loi(s),
        GiaTri::Nguyen(n) => O::Nguyen(i64::try_from(n).or_else(|_| khong_chac("số quá lớn trong sổ"))?),
        GiaTri::Thuc(x) => O::Thuc(x),
        GiaTri::Dung(b) => O::Bool(b),
        GiaTri::Luc(_) | GiaTri::DoiTuong => return khong_chac("ô ngày giờ / công thức mảng trong sổ"),
    })
}

/// `dat_chu(cell, v)` — ô dữ liệu, chữ "=…" giữ là ô chữ; `cong_thuc`: ô công thức cố ý (cột Kiểm tra), gán như `cell.value = v`.
fn gia_tri_cua(v: &O, cong_thuc: bool) -> Result<GiaTri, LoiSo> {
    Ok(match v {
        O::Trong => GiaTri::Rong,
        O::Chu(s) => if cong_thuc { GiaTri::tu_chu(s) } else { GiaTri::chu_thuan(s) }.or_else(|_| khong_chac("chữ có ký tự điều khiển"))?,
        O::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
        O::Thuc(x) => GiaTri::Thuc(*x),
        O::Bool(b) => GiaTri::Dung(*b),
        _ => return khong_chac("giá trị ô lạ"),
    })
}

/// Sheet của sổ đã nạp → bảng ô (`ws.max_row` dòng), danh sách chọn.
fn doc_sheet(so: &mut So<'_>, i: usize, ten: &str) -> Result<SheetRa, LoiSo> {
    let ws = so.sheet(i).or_else(|e| khong_chac(format!("đọc sheet sổ: {e}")))?;
    let (max_r, max_c) = (ws.dong_cuoi(), ws.cot_cuoi());
    let mut o = Vec::new();
    for r in 1..=max_r {
        let d = ws.dong(r, max_c, false).or_else(|e| khong_chac(format!("đọc dòng sổ: {e}")))?;
        o.push(d.into_iter().map(o_cua).collect::<Result<Vec<_>, _>>()?);
    }
    let chon = ws
        .kiem_du_lieu()
        .or_else(|e| khong_chac(format!("danh sách chọn của sổ: {e}")))?
        .into_iter()
        .map(|k| Chon {
            vung: k
                .vung
                .cac()
                .iter()
                .map(|v| VungB2 {
                    cot_dau: v.cot.0 as usize,
                    dong_dau: v.hang.0 as usize,
                    cot_cuoi: v.cot.1 as usize,
                    dong_cuoi: v.hang.1 as usize,
                })
                .collect(),
            cong_thuc: k.cong_thuc.unwrap_or_default(),
            cho_trong: false,
            bao_loi: None,
            hien_loi: false,
        })
        .collect();
    Ok(SheetRa {
        ten: ten.to_string(),
        o,
        chon,
        ..SheetRa::default()
    })
}

/// Áp phần đổi của một sheet (trước → sau) vào sổ.
fn ap_sheet(so: &mut So<'_>, i: usize, truoc: &SheetRa, sau: &SheetRa) -> Result<(), LoiSo> {
    let (ws, k) = so.sua(i).or_else(|e| khong_chac(format!("mở sheet sổ để sửa: {e}")))?;
    for r in 1..=sau.so_dong() {
        let n = sau.o.get(r - 1).map_or(0, Vec::len);
        for c in 1..=n {
            let (a, b) = (truoc.doc(r, c), sau.doc(r, c));
            if a != b {
                let (h, cot) = (u32::try_from(r).unwrap_or(u32::MAX), u32::try_from(c).unwrap_or(u32::MAX));
                ws.dat(k, h, cot, gia_tri_cua(b, sau.cong_thuc.contains(&(r, c)))?)
                    .or_else(|e| khong_chac(format!("ghi ô sổ: {e}")))?;
            }
        }
    }
    for ((r, c), kieu) in &sau.kieu {
        if let Some(dd) = kieu.dinh_dang {
            let (h, cot) = (u32::try_from(*r).unwrap_or(u32::MAX), u32::try_from(*c).unwrap_or(u32::MAX));
            ws.doi_kieu(k, h, cot, &Doi::default().dang_so(dd))
                .or_else(|e| khong_chac(format!("định dạng ô sổ: {e}")))?;
        }
        if kieu.dam || kieu.nen.is_some() || kieu.giua || kieu.vien {
            return khong_chac("kiểu ô sổ khác định dạng");
        }
    }
    if sau.chon.len() != truoc.chon.len() {
        return khong_chac("số danh sách chọn của sổ đổi");
    }
    let mut cac = ws.kiem_du_lieu_mut();
    for (j, (a, b)) in truoc.chon.iter().zip(&sau.chon).enumerate() {
        if a.vung != b.vung {
            match cac.get_mut(j) {
                Some(t) => t.dat("sqref", &b.sqref()),
                None => return khong_chac("danh sách chọn của sổ"),
            }
        }
    }
    Ok(())
}

/// Một lượt: nạp, đánh dấu, ghi khi có ô đổi.
fn mot_luot(path: &Path, backup_dir: &Path, ts: &ThamSo, ghi: &mut SoGhi) -> Result<Result<KqDanhDau, ()>, LoiSo> {
    let dau = dau_so(path);
    let b = fs::read(path).or_else(|e| khong_chac(format!("đọc sổ: {}", e.kind())))?;
    let mut so = So::mo(&b[..]).or_else(|e| khong_chac(format!("mở sổ: {e}")))?;
    let ten_file = cau_hinh::tep::ten(path);
    let mut vi_tri = Vec::new();
    let mut cac = Vec::new();
    for ten in [TRACKER_SHEET, OCR_SHEET] {
        if let Some(i) = so.vi_tri(ten) {
            cac.push(doc_sheet(&mut so, i, ten)?);
            vi_tri.push(i);
        }
    }
    let truoc = cac.clone();
    let (kq, sua, so_bang) = buoc_2::so_bang::danh_dau_da_thu(cac, &ten_file, ts).map_err(|e| match e {
        buoc_2::Loi::KeyError(c) => LoiSo::KeyError(loi::py::repr_ds(&[c]).trim_start_matches('[').trim_end_matches(']').to_string()),
        buoc_2::Loi::CauTrucCu(c) => LoiSo::CauTrucCu(c),
        e => LoiSo::KhongChac(format!("đánh dấu sổ: {e:?}")),
    })?;
    if !sua {
        return Ok(Ok(kq));
    }
    let sau = so_bang.ra();
    if sau.len() != truoc.len() {
        return khong_chac("thêm sheet HỒ SƠ OCR vào sổ");
    }
    for ((i, a), s) in vi_tri.iter().zip(&truoc).zip(&sau) {
        if a.ten != s.ten {
            return khong_chac("thứ tự sheet sổ");
        }
        ap_sheet(&mut so, *i, a, s)?;
    }
    // như openpyxl lưu sổ: bỏ giá trị tính sẵn của ô công thức, bật tính lại khi mở (sổ đã qua Excel có số cũ của cột Kiểm tra…)
    crate::bang_xlsx::bo_gia_tri_nho(&mut so).or_else(|e| khong_chac(format!("bỏ giá trị tính sẵn của sổ: {e}")))?;
    so.tinh_lai_mac_dinh();
    let ra = so.xong().or_else(|e| khong_chac(format!("ghi sổ: {e}")))?;
    // luu_so: sao lưu, dọn sao lưu cũ, ghi file tạm, kiểm dấu, đổi tên
    ghi.tao_thu_muc(backup_dir)
        .or_else(|e| khong_chac(format!("thư mục sao lưu: {}", e.kind())))?;
    let ban_sao = backup_dir.join(format!(
        "{}_{}.xlsx",
        cau_hinh::tep::than(&ten_file),
        Local::now().format("%Y%m%d_%H%M%S_%6f")
    ));
    ghi.truoc_khi_ghi(&ban_sao);
    chep2(path, &ban_sao).or_else(|e| khong_chac(format!("sao lưu sổ: {}", e.kind())))?;
    don_sao_luu(backup_dir, 30, ".xlsx", 14);
    let tam = path.with_file_name(format!(
        "{}.{}{}.tmp",
        cau_hinh::tep::than(&ten_file),
        std::process::id(),
        SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .map_or(0, |d| d.subsec_nanos())
    ));
    fs::write(&tam, &ra).or_else(|e| khong_chac(format!("ghi file tạm của sổ: {}", e.kind())))?;
    if dau_so(path) != dau {
        let _ = fs::remove_file(&tam);
        return Ok(Err(()));
    }
    ghi.truoc_khi_ghi(path);
    if let Err(e) = fs::rename(&tam, path) {
        let _ = fs::remove_file(&tam);
        return if la_quyen(&e) {
            Err(LoiSo::Quyen)
        } else {
            khong_chac(format!("thay sổ: {}", e.kind()))
        };
    }
    Ok(Ok(kq))
}

/// PermissionError của Python trên Windows: từ chối truy cập, file đang bị mở (sharing / lock violation)
pub fn la_quyen(e: &io::Error) -> bool {
    e.kind() == io::ErrorKind::PermissionDenied || matches!(e.raw_os_error(), Some(5 | 32 | 33))
}

/// `shutil.copy2`: chép nội dung, quyền và giờ sửa
pub fn chep2(a: &Path, b: &Path) -> io::Result<()> {
    fs::copy(a, b)?;
    let m = fs::metadata(a)?;
    let f = fs::OpenOptions::new().write(true).open(b)?;
    let mut t = fs::FileTimes::new();
    if let Ok(x) = m.modified() {
        t = t.set_modified(x);
    }
    if let Ok(x) = m.accessed() {
        t = t.set_accessed(x);
    }
    f.set_times(t)
}

/// `danh_dau_da_thu(path, cap_nhat, backup_dir, loai=, thua=, tep=)`
pub fn danh_dau_da_thu(path: &Path, backup_dir: &Path, ts: &ThamSo, ghi: &mut SoGhi) -> Result<KqDanhDau, LoiSo> {
    for _ in 0..3 {
        if let Ok(kq) = mot_luot(path, backup_dir, ts, ghi)? {
            return Ok(kq);
        }
    }
    Err(LoiSo::DaDoi)
}

/// Ô sổ của một giá trị buoc_5 (chỉ kiểu đơn)
pub fn o_tu_v(v: &loi::gia::V) -> Result<O, LoiSo> {
    use loi::gia::V;
    Ok(match v {
        V::Rong => O::Trong,
        V::Dung(b) => O::Bool(*b),
        V::So(n) => O::Nguyen(*n),
        V::Thuc(x) => O::Thuc(*x),
        V::Chu(s) => O::Chu(s.clone()),
        V::Chung(x) => o_tu_v(x)?,
        _ => return khong_chac("giá trị thửa không phải kiểu đơn"),
    })
}
