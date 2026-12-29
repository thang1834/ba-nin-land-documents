//! Ghi sổ bàn giao (scripts/ban_giao.py `ledger_bytes`, `_write_entries`, `mark_report_handed_over`, `unmark_report`). Đọc sổ, thêm / bỏ dòng: `cau_hinh::ban_giao`.

use std::path::Path;

use cau_hinh::ban_giao::{COT, SHEET, bo_khoi, doc, ten_may, them_bao_cao};
use cau_hinh::json::{J, Tu};
use chrono::{Local, NaiveDate};
use xlsx::{GiaTri, So};

use crate::{Kq, khong_chac, loi_tep, tep};

const RONG: [f64; 10] = [20.0, 18.0, 16.0, 48.0, 14.0, 30.0, 9.0, 18.0, 20.0, 14.0];

fn o(v: &J) -> Kq<GiaTri> {
    Ok(match v {
        J::Rong => GiaTri::Rong,
        J::Dung(b) => GiaTri::Dung(*b),
        J::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
        J::Lon(s) => match s.parse::<i128>() {
            Ok(n) => GiaTri::Nguyen(n),
            Err(_) => return khong_chac("số quá lớn"),
        },
        J::Thuc(x) if x.is_finite() => GiaTri::Thuc(*x),
        J::Chu(s) => GiaTri::chu_thuan(s)?,
        _ => return khong_chac("giá trị sổ lạ"),
    })
}

/// `noi_dung`: dòng sổ → byte xlsx của cả sổ.
pub fn noi_dung(dong: &[Tu]) -> Kq<Vec<u8>> {
    let mut so = So::moi(SHEET)?;
    let (ws, k) = so.sua(0)?;
    ws.them_dong(k, COT.iter().map(|(t, _)| GiaTri::Chu((*t).to_string())))?;
    let trong = J::from("");
    for d in dong {
        let v = COT
            .iter()
            .map(|(_, khoa)| o(d.lay(khoa).unwrap_or(&trong)))
            .collect::<Kq<Vec<_>>>()?;
        ws.them_dong(k, v)?;
    }
    for (c, r) in (1..).zip(RONG) {
        ws.rong_cot(c, r);
    }
    ws.khoa_khung("A2")?;
    Ok(so.xong()?)
}

/// `_ghi`: ghi toàn bộ sổ (sao lưu đầu ngày, file tạm rồi thay). PermissionError khi sổ đang mở trong Excel.
pub fn ghi(path: &Path, dong: &[Tu]) -> Kq<()> {
    if let Some(d) = path.parent() {
        std::fs::create_dir_all(d).map_err(loi_tep(d))?;
    }
    if path.exists() {
        tep::sao_luu_dau_ngay(path)?;
    }
    let b = noi_dung(dong)?;
    tep::ghi_qua_tam(path, &b, || Ok(()))
}

/// `mark_report_handed_over`: đánh dấu báo cáo đã bàn giao ngày `ngay` → số hồ sơ. `ho_so`: {mã: {'phien', 'thon', 'dong', 'dau'}}.
pub fn ghi_bao_cao(path: &Path, bao_cao: &str, ho_so: &Tu, ngay: NaiveDate, ghi_chu: &str) -> Kq<usize> {
    let (dong, n) = them_bao_cao(&doc(path)?, bao_cao, ho_so, ngay, ghi_chu, Local::now(), &ten_may());
    ghi(path, &dong)?;
    Ok(n)
}

/// `unmark_report`: bỏ đánh dấu bàn giao của một báo cáo → số hồ sơ đã bỏ.
pub fn bo_bao_cao(path: &Path, bao_cao: &str) -> Kq<usize> {
    let (dong, n) = bo_khoi(&doc(path)?, bao_cao);
    if n > 0 {
        ghi(path, &dong)?;
    }
    Ok(n)
}
