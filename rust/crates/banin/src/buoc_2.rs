//! `banin buoc-2`: Bước 2 (scripts/2_gcn_tracker.py) — thêm thửa mới của kết quả Bước 1 vào sổ theo dõi THEO_DOI_GCN.xlsx. Phần tính ở
//! crate `buoc_2`; ở đây đọc file như pandas, sao lưu sổ cũ, ghi sổ qua file tạm rồi thay, đọc lại / ghép lại khi sổ bị ghi ở nơi khác
//! trong lúc chạy (dấu sổ: giờ sửa, cỡ, mã file).
//!
//! In ra stdout một lần sau khi xong (bản Python in dần) để còn nhường được bản Python ([`crate::nhuong::MA_NHUONG`]) mà chưa in gì.

use std::fs;
use std::path::{Path, PathBuf};

use buoc_2::cot::{CONFLICT_SHEET, SOURCE_SHEETS};
use buoc_2::ghep::merge;
use buoc_2::ghi::write_tracker;
use buoc_2::nguon::{BangSo, read_dien, read_existing, read_source};
use cau_hinh::duong_dan::cua_dia_ban;
use cau_hinh::{CauHinh, Loi, tep};
use chrono::Local;

use crate::buoc_1::loi_tep;
use crate::doc_xlsx::{bang_b2, mo};
use crate::ghi_xlsx::so_buoc_2;
use crate::nhuong::{self, Kq, Ngung};
use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, ThamSo, mot};

const VACH: &str = "================================================================================";
/// Lý do trong vòng ghi: sổ đổi so với dấu lúc đọc (`SoDaDoi`)
const DA_DOI: &str = "sổ vừa được ghi ở nơi khác";

pub fn lenh() -> Lenh {
    Lenh {
        ten: "buoc-2",
        mo_ta: "Bước 2: bảng theo dõi xác minh chủ và GCN",
        tham_so: vec![
            ThamSo {
                bat_buoc: true,
                ..mot(&["--input"], Kieu::Mot, "INPUT", "PHAN_LOAI_DAT.xlsx của Bước 1")
            },
            mot(
                &["--tracker"],
                Kieu::Mot,
                "TRACKER",
                "Sổ theo dõi (mặc định theo_doi/THEO_DOI_GCN.xlsx của địa bàn)",
            ),
            DIA_BAN,
        ],
    }
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> cau_hinh::Kq<u8> {
    nhuong::ket("buoc-2", chay_kq(c, ts))
}

fn in_ra(dong: &[String]) {
    use std::io::Write;
    let mut o = std::io::stdout().lock();
    for d in dong {
        let _ = writeln!(o, "{d}");
    }
    let _ = o.flush();
}

/// Lỗi của crate `buoc_2` → lệnh (SystemExit, Python chết, hay nhường).
fn loi_b2(e: buoc_2::Loi) -> Ngung {
    match e {
        buoc_2::Loi::Thoat(c) => Ngung::Loi(Loi::Dung(c)),
        buoc_2::Loi::KeyError(c) => Ngung::Loi(Loi::Khac("KeyError", c)),
        buoc_2::Loi::CauTrucCu(c) => Ngung::Loi(Loi::Khac("OldRegisterStructure", c)),
        buoc_2::Loi::KhongChac(l) => Ngung::Nhuong(l.into()),
    }
}

/// `dau_so`: (giờ sửa ns, cỡ, mã file) — None khi chưa có. Mọi nơi ghi sổ đều ghi file tạm rồi đổi tên nên mã file đổi cả khi giờ trùng
/// (Windows: giờ tạo của file thay cho số inode).
fn dau_so(p: &Path) -> Option<(i128, u64, u128)> {
    let m = fs::metadata(p).ok()?;
    #[cfg(unix)]
    let ma = u128::from(std::os::unix::fs::MetadataExt::ino(&m));
    #[cfg(windows)]
    let ma = u128::from(std::os::windows::fs::MetadataExt::creation_time(&m));
    #[cfg(not(any(unix, windows)))]
    let ma = 0u128;
    Some((tep::gio_sua_ns(&m), m.len(), ma))
}

/// Mở và đọc một sổ như pandas; lỗi như bản Python (pandas ném) thì in các dòng đã có rồi dừng.
fn doc_so(p: &Path, dong: &[String]) -> Kq<BangSo> {
    match mo(p).and_then(|mut so| bang_b2(&mut so)) {
        Ok(b) => Ok(b),
        Err(Ngung::Loi(e)) => {
            in_ra(dong);
            Err(Ngung::Loi(e))
        }
        Err(n) => Err(n),
    }
}

/// Nguồn Bước 1 như `_doc_sheet` (`pd.read_excel` đoán định dạng theo byte đầu — `inspect_excel_format`): không phải zip / xls (cả file
/// rỗng) → ValueError ở mọi sheet → không có sheet nào (script in "⚠ Không có sheet …" rồi dừng); xls, hay zip mà crate `xlsx` không mở
/// được (pandas đọc .ods, hay chết kiểu khác) → nhường. Không đọc được byte đầu (thư mục, không có quyền) → như sổ thường.
fn doc_nguon(p: &Path, dong: &[String]) -> Kq<BangSo> {
    use std::io::Read;
    let mut dau = Vec::with_capacity(8);
    let doc = fs::File::open(p).and_then(|f| f.take(8).read_to_end(&mut dau));
    if doc.is_ok() {
        if matches!(dau.first(), Some(0x09 | 0xD0)) {
            return nhuong::nhuong("nguồn dạng xls");
        }
        if !dau.starts_with(b"PK\x03\x04") {
            return Ok(BangSo { sheet: Vec::new() });
        }
        return match mo(p).and_then(|mut so| bang_b2(&mut so)) {
            Err(Ngung::Loi(_)) => nhuong::nhuong("nguồn zip không mở được như xlsx"),
            r => r,
        };
    }
    doc_so(p, dong)
}

/// Kết quả của crate: lỗi SystemExit / Python chết thì in các dòng đã có rồi dừng; nhường thì không in.
fn hoac<T>(r: buoc_2::Kq<T>, dong: &[String]) -> Kq<T> {
    r.map_err(|e| {
        let n = loi_b2(e);
        if matches!(n, Ngung::Loi(_)) {
            in_ra(dong);
        }
        n
    })
}

fn chay_kq(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    let tracker = match ts.lay("--tracker").filter(|t| !t.is_empty()) {
        Some(t) => tep::path(t),
        None => c.ap_dung_dia_ban(ts.lay("--dia-ban"), None)?.theo_doi,
    };
    let src = tep::path(ts.lay("--input").unwrap_or_default());
    let mut dong = vec![
        VACH.to_string(),
        "BƯỚC 2: THEO DÕI XÁC MINH CHỦ VÀ GCN".to_string(),
        VACH.to_string(),
    ];
    let (duong_nguon, duong_so, ten_so) = (tep::chu(&src), tep::chu(&tracker), tep::ten(&tracker));
    if !src.exists() {
        in_ra(&dong);
        return Err(Ngung::Loi(Loi::Dung(format!("✗ Không thấy nguồn {duong_nguon}"))));
    }
    dong.push(format!("\n📂 Nguồn Bước 1: {duong_nguon}"));
    let nguon = doc_nguon(&src, &dong)?;
    let src_df = hoac(read_source(&nguon, &mut dong), &dong)?;
    dong.push(format!("   ✓ {} thửa từ {} sheet", src_df.so_dong, SOURCE_SHEETS.len()));
    let dien = hoac(read_dien(&nguon), &dong)?;
    if let Some(d) = &dien {
        dong.push(format!(
            "   ✓ {} thửa Đất UBND / Đất khác — chỉ điền ô trống của dòng đã có trong sổ, không thêm thửa mới",
            d.so_dong
        ));
    }
    if let Some(cha) = tracker.parent() {
        fs::create_dir_all(cha).map_err(loi_tep(cha))?;
    }
    // config.THEO_DOI_BACKUP: của địa bàn đang chọn (cả khi --tracker trỏ nơi khác); chưa chọn địa bàn → <thư mục sổ>/sao_luu
    let thu_muc_sl = c
        .dia_ban
        .as_deref()
        .and_then(|d| cua_dia_ban(&c.goc_du_lieu, d).ok())
        .map(|d| d.theo_doi_backup)
        .unwrap_or_else(|| tracker.parent().unwrap_or(Path::new("")).join("sao_luu"));
    let mut xong = None;
    for _ in 0..3 {
        let dau = dau_so(&tracker);
        let so_cu = if tracker.exists() { Some(doc_so(&tracker, &dong)?) } else { None };
        let existing = hoac(read_existing(so_cu.as_ref(), &ten_so, &duong_so, &mut dong), &dong)?;
        let mut sao_luu: Option<PathBuf> = None;
        if let Some(e) = &existing {
            let sl = thu_muc_sl.join(format!("THEO_DOI_GCN_{}.xlsx", Local::now().format("%Y%m%d_%H%M%S_%6f")));
            dong.push(format!(
                "   ✓ Bảng theo dõi hiện có {} dòng; đã sao lưu: {}",
                e.so_dong,
                tep::chu(&sl)
            ));
            sao_luu = Some(sl);
        }
        let ghep = hoac(merge(&src_df, existing.as_ref(), dien.as_ref(), &mut dong), &dong)?;
        let sheets = hoac(write_tracker(&ghep.out, &ghep.xung_dot), &dong)?;
        let b = so_buoc_2(&sheets)?;
        if let Some(sl) = &sao_luu {
            fs::create_dir_all(&thu_muc_sl).map_err(loi_tep(&thu_muc_sl))?;
            if let Err(e) = so_sach::tep::chep(&tracker, sl) {
                in_ra(&dong);
                return Err(loi_so_sach(e));
            }
        }
        let ghi = so_sach::tep::ghi_qua_tam(&tracker, &b, || {
            if dau_so(&tracker) == dau {
                Ok(())
            } else {
                Err(so_sach::Loi::KhongChac(DA_DOI.into()))
            }
        });
        match ghi {
            Ok(()) => {
                xong = Some(ghep);
                break;
            }
            Err(so_sach::Loi::KhongChac(l)) if l == DA_DOI => dong.push(
                "   ⚠ Sổ theo dõi vừa được ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc ghép — đọc lại sổ, ghép lại".to_string(),
            ),
            Err(e) => {
                in_ra(&dong);
                return Err(loi_so_sach(e));
            }
        }
    }
    let Some(ghep) = xong else {
        in_ra(&dong);
        return Err(Ngung::Loi(Loi::Dung(
            "✗ Sổ theo dõi liên tục bị ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc Bước 2 chạy — chưa ghi gì; lưu xong / đóng Excel \
             rồi chạy lại Bước 2"
                .to_string(),
        )));
    };
    dong.push(format!("\n{VACH}"));
    dong.push("✅ HOÀN THÀNH".to_string());
    dong.push(format!("📁 {duong_so}"));
    dong.push(format!(
        "   Giữ {} dòng cũ, thêm {} thửa mới, tổng {}; xung đột nguồn: {}",
        ghep.so_cu,
        ghep.so_moi,
        ghep.out.so_dong,
        ghep.xung_dot.len()
    ));
    if !ghep.xung_dot.is_empty() {
        dong.push(format!(
            "   ⚠ Xem sheet \"{CONFLICT_SHEET}\" và tự quyết định, script không ghi đè."
        ));
    }
    dong.push(VACH.to_string());
    in_ra(&dong);
    Ok(0)
}

/// Lỗi chép / ghi file (OSError như bản Python).
fn loi_so_sach(e: so_sach::Loi) -> Ngung {
    match e {
        so_sach::Loi::Py(e) => Ngung::Loi(e),
        so_sach::Loi::KhongChac(l) => Ngung::Loi(Loi::Khac("OSError", l)),
    }
}
