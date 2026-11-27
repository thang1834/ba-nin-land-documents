//! Chia bảng rà soát cho nhiều người và đọc bảng trả về (phần đọc ghi xlsx / ZIP của ui/core/chia_gop_ra_soat.py). So ba chiều làm ở nơi
//! khác; [`ghi_gop`] nhận kết quả đã chọn.

use std::collections::BTreeSet;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use cau_hinh::duong_dan::Phien;
use cau_hinh::json::{self, J, Tu as TuJ};
use cau_hinh::tep as ct;
use chrono::{Datelike, Local, NaiveDateTime, Timelike};
use loi::gia::Tu;
use loi::ma::ten_thu_muc_ho_so;
use loi::py;
use xlsx::{Doi, GiaTri, chu_cot};
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipWriter};

use crate::gia::chu_o;
use crate::ra_soat::{self, SHEET};
use crate::{Kq, Loi, gia_tri_loi, khoa_loi, loi_tep, ten, tep};

pub const TAB_CHIA: &str = "_CHIA";
pub const THU_MUC: &str = "chia";
pub const TEP_GOC: &str = "goc.xlsx";
pub const TEP_CHIA: &str = "chia.json";

/// `loc_bang`: chép bảng `nguon` sang `dich`, tab Rà soát chỉ còn dòng của các mã `mas` (giữ định dạng, ô vàng, tab phụ), thêm tab ẩn
/// `_CHIA` (A1 = JSON `dau`, từ A2 mỗi ô một mã) → số dòng còn lại.
pub fn loc_bang(nguon: &Path, dich: &Path, mas: &BTreeSet<String>, dau: &J) -> Kq<usize> {
    let mut so = ra_soat::mo_ghi(nguon)?;
    let Some(i) = so.vi_tri(SHEET) else {
        return khoa_loi(format!("Worksheet {SHEET} does not exist."));
    };
    let (ws, _) = so.sua(i)?;
    let hm = ra_soat::doc::tieu_de_cot(ws, false)?;
    let Some(cm) = ra_soat::doc::cot_cua(&hm, "Mã hồ sơ") else {
        return khoa_loi("Mã hồ sơ".to_string());
    };
    let cuoi = ws.dong_cuoi();
    // bản Python: `_mo_ghi` (iter_rows từ dòng 2) và `_header_map` (ws[1]) tạo ô trống tới cột cuối ở mọi dòng, nên `ws.max_column` sau
    // khi xóa dòng vẫn là cột cuối lúc trước (ô xa nhất có thể nằm ở dòng bị xóa)
    let cot_truoc = ws.cot_cuoi();
    let mut bo = Vec::new();
    for r in 2..=cuoi {
        if !mas.contains(&chu_o(&ws.gia_tri(r, cm)?)?) {
            bo.push(r);
        }
    }
    let con = (cuoi as usize).saturating_sub(1 + bo.len());
    let mut khuc: Vec<(u32, u32)> = Vec::new();
    for r in bo {
        match khuc.last_mut() {
            Some(k) if k.0 + k.1 == r => k.1 += 1,
            _ => khuc.push((r, 1)),
        }
    }
    for (r, n) in khuc.into_iter().rev() {
        ws.xoa_dong(r, n)?;
    }
    if ws.khoi("autoFilter").and_then(|t| t.lay("ref")).is_some_and(|r| !r.is_empty()) {
        ws.loc(&format!("A1:{}{}", chu_cot(cot_truoc), 2.max(con + 1)));
    }
    if let Some(j) = so.vi_tri(TAB_CHIA) {
        so.xoa_sheet(j)?;
    }
    let j = so.them_sheet(TAB_CHIA, None)?;
    {
        let (ws, k) = so.sua(j)?;
        ws.dat(k, 1, 1, GiaTri::tu_chu(&json::ghi(dau, None, false))?)?;
        for (r, m) in (2..).zip(mas) {
            ws.dat(k, r, 1, GiaTri::chu_thuan(m)?)?;
            ws.doi_kieu(k, r, 1, &Doi::default().dang_so("@"))?;
        }
    }
    so.dat_trang_thai(j, "hidden")?;
    so.tinh_lai_mac_dinh();
    let b = so.xong()?;
    fs::write(dich, b).map_err(loi_tep(dich))?;
    Ok(con)
}

/// `doc_dau_chia`: tab ẩn `_CHIA` → {id, phien, nguoi, luc, bang, ma: [mã]}; không có tab / tab hỏng / không mở được → None.
pub fn doc_dau_chia(path: &Path) -> Kq<Option<J>> {
    if tep::kiem_duoi(path).is_err() {
        return Ok(None);
    }
    let Ok(b) = fs::read(path) else { return Ok(None) };
    let mut so = match tep::mo(b) {
        Ok(so) => so,
        Err(Loi::KhongChac(s)) => return Err(Loi::KhongChac(s)),
        Err(_) => return Ok(None),
    };
    let Some(i) = so.vi_tri(TAB_CHIA) else { return Ok(None) };
    let hang: Vec<GiaTri> = so
        .dong_ro(i, 1, false)?
        .into_iter()
        .map(|r| r.into_iter().next().unwrap_or_default())
        .collect();
    let Some(GiaTri::Chu(dau)) = hang.first() else {
        return Ok(None);
    };
    let Ok(J::Tu(mut dau)) = json::doc(dau) else { return Ok(None) };
    if !dau.lay("id").is_some_and(J::co) {
        return Ok(None);
    }
    let ma = hang.iter().skip(1).filter(|v| !v.trong()).map(chu_o).collect::<Kq<Vec<_>>>()?;
    dau.dat("ma", J::from(ma));
    Ok(Some(J::Tu(dau)))
}

/// `_kiem_giao`: [(tên, [mã])] → [(tên, tên file an toàn, [mã])]; sai → ValueError (câu cho người dùng).
fn kiem_giao(giao: &[(String, Vec<String>)], ma_bang: &BTreeSet<String>) -> Kq<Vec<(String, String, Vec<String>)>> {
    let (mut kq, mut da_ten, mut da_ma) = (Vec::new(), BTreeSet::new(), Vec::<(String, String)>::new());
    for (ten, ma) in giao {
        let ten = py::noi_tu(ten);
        let tep = ten_thu_muc_ho_so(&ten);
        if ten.is_empty() || tep.is_empty() {
            return gia_tri_loi("Tên người nhận còn trống — gõ tên từng người.".to_string());
        }
        if !da_ten.insert(py::casefold(&tep)) {
            return gia_tri_loi(format!("Tên người nhận \"{ten}\" bị trùng — mỗi người một tên khác nhau."));
        }
        let mut ds: Vec<String> = Vec::new();
        for m in ma {
            if !ds.contains(m) {
                ds.push(m.clone());
            }
        }
        if ds.is_empty() {
            return gia_tri_loi(format!(
                "{ten} chưa được giao hồ sơ nào — giao ít nhất một hồ sơ hoặc bỏ người này."
            ));
        }
        for m in &ds {
            if !ma_bang.contains(m) {
                return gia_tri_loi(format!("Hồ sơ {m} không có trong bảng rà soát — bấm ↻ Đọc lại rồi chia lại."));
            }
            if let Some((_, ai)) = da_ma.iter().find(|x| x.0 == *m) {
                return gia_tri_loi(format!("Hồ sơ {m} đang giao cho cả {ai} và {ten} — mỗi hồ sơ chỉ giao một người."));
            }
            da_ma.push((m.clone(), ten.clone()));
        }
        kq.push((ten, tep, ds));
    }
    if kq.is_empty() {
        return gia_tri_loi("Chưa giao hồ sơ cho ai.".to_string());
    }
    Ok(kq)
}

/// Một file vào ZIP không nén, giờ sửa theo giờ máy như zipfile.
fn them_zip(z: &mut ZipWriter<fs::File>, f: &Path, ten: &str) -> Kq<()> {
    let m = fs::metadata(f).map_err(loi_tep(f))?;
    let gio = ct::gio_may(m.modified().map_err(loi_tep(f))?);
    let luc = (|| -> Option<zip::DateTime> {
        let n = |x: u32| u8::try_from(x).ok();
        zip::DateTime::from_date_and_time(
            u16::try_from(gio.year()).ok()?,
            n(gio.month())?,
            n(gio.day())?,
            n(gio.hour())?,
            n(gio.minute())?,
            n(gio.second())?,
        )
        .ok()
    })();
    let Some(luc) = luc else {
        return crate::khong_chac("giờ sửa file ngoài khoảng ZIP nhận");
    };
    let tuy = SimpleFileOptions::default()
        .compression_method(CompressionMethod::Stored)
        .last_modified_time(luc)
        .large_file(m.len() >= 0xFFFF_FFFF);
    z.start_file(ten, tuy).map_err(|e| Loi::KhongChac(format!("ZIP: {e}")))?;
    let mut doc = fs::File::open(f).map_err(loi_tep(f))?;
    io::copy(&mut doc, z).map_err(loi_tep(f))?;
    Ok(())
}

/// `chia_phien`: chia bảng `bang` của phiên cho từng người → (nội dung chia.json, thư mục lần chia). ValueError khi giao sai.
pub fn chia_phien(
    td: &Phien,
    bang: &Path,
    phien: &str,
    giao: &[(String, Vec<String>)],
    tien_to_zip: &str,
    luc: NaiveDateTime,
) -> Kq<(J, PathBuf)> {
    let rows = ra_soat::doc(bang, false)?;
    let ma_bang: BTreeSet<String> = rows
        .iter()
        .map(|r| r.lay("_ma_ho_so").and_then(loi::gia::V::chu).unwrap_or_default().to_string())
        .collect();
    let ds = kiem_giao(giao, &ma_bang)?;
    let ma_chia = luc.format("%Y%m%d_%H%M%S").to_string();
    let goc = td.dot.join(THU_MUC);
    let mut d = goc.join(&ma_chia);
    let mut n = 1;
    while d.exists() {
        n += 1;
        d = goc.join(format!("{ma_chia}_{n}"));
    }
    let ma_chia = ten(&d);
    fs::create_dir_all(&d).map_err(loi_tep(&d))?;
    tep::chep(bang, &d.join(TEP_GOC))?;
    let tien_to = tien_to_zip.trim_matches('/');
    let luc_iso = luc.format("%Y-%m-%dT%H:%M:%S").to_string();
    let ten_bang = ten(bang);
    let mut nguoi = Vec::new();
    for (ten_nguoi, tep_nguoi, ma) in ds {
        let tam = d.join(format!("_{tep_nguoi}.xlsx.tmp"));
        let mut dau = TuJ::default();
        dau.dat("id", ma_chia.as_str());
        dau.dat("phien", phien);
        dau.dat("nguoi", ten_nguoi.as_str());
        dau.dat("luc", luc_iso.as_str());
        dau.dat("bang", ten_bang.as_str());
        let mas: BTreeSet<String> = ma.iter().cloned().collect();
        let ten_zip = format!("{phien}__{tep_nguoi}.zip");
        let mut thieu = Vec::new();
        let kq = (|| -> Kq<usize> {
            let so_dong = loc_bang(bang, &tam, &mas, &J::Tu(dau))?;
            let p = d.join(&ten_zip);
            let mut z = ZipWriter::new(fs::File::create(&p).map_err(loi_tep(&p))?);
            them_zip(&mut z, &tam, &format!("{tien_to}/{ten_bang}"))?;
            for x in [&td.manifest, &td.tong_ket] {
                if x.is_file() {
                    them_zip(&mut z, x, &format!("{tien_to}/{}", ten(x)))?;
                }
            }
            for m in &ma {
                let hs = td.ho_so.join(ten_thu_muc_ho_so(m));
                if !hs.is_dir() {
                    thieu.push(m.clone());
                    continue;
                }
                let mut tep_hs: Vec<PathBuf> = ct::cay(&hs).into_iter().filter(|p| p.is_file()).collect();
                tep_hs.sort_by_cached_key(|p| ct::khoa_sap(p));
                for f in tep_hs {
                    them_zip(&mut z, &f, &format!("{tien_to}/ho_so/{}", ct::tuong_doi(&f, &td.ho_so)))?;
                }
            }
            z.finish().map_err(|e| Loi::KhongChac(format!("ZIP: {e}")))?;
            Ok(so_dong)
        })();
        let _ = fs::remove_file(&tam);
        let mut x = TuJ::default();
        x.dat("ten", ten_nguoi.as_str());
        x.dat("ma", J::from(ma));
        x.dat("so_dong", kq?);
        x.dat("zip", ten_zip);
        x.dat("thieu_ho_so", J::from(thieu));
        x.dat("gop", J::Rong);
        nguoi.push(J::Tu(x));
    }
    let mut kq = TuJ::default();
    kq.dat("id", ma_chia.as_str());
    kq.dat("phien", phien);
    kq.dat("luc", luc_iso);
    kq.dat("bang", ten_bang);
    kq.dat("nguoi", J::Ds(nguoi));
    let kq = J::Tu(kq);
    ct::ghi_chu(&d.join(TEP_CHIA), &json::ghi(&kq, Some(1), false)).map_err(Loi::Py)?;
    Ok((kq, d))
}

/// Giờ máy hiện tại không có phần lẻ giây (mặc định của `chia_phien`).
pub fn bay_gio() -> NaiveDateTime {
    let t = Local::now().naive_local();
    t.with_nanosecond(0).unwrap_or(t)
}

/// Hàm `ra_soat.ly_do_khong_xoa(các dòng còn lại, dòng)`: Some = không xóa được, vì…
pub type LyDo<'a> = &'a dyn Fn(&[Tu], &Tu) -> Kq<Option<String>>;

/// Kết quả gộp đã chọn: ô sửa theo ID, dòng thêm, ID dòng xóa.
pub struct Gop<'a> {
    pub doi: &'a [(String, Tu)],
    pub moi: &'a [Tu],
    pub xoa: &'a [String],
    /// Dòng bảng chính lúc so.
    pub chinh: &'a [Tu],
    pub sao_luu: Option<&'a Path>,
    /// Giờ sửa lúc nạp (BangDaDoi khi khác).
    pub gio: Option<f64>,
}

/// Phần ghi của `ap_dung`: một lần sửa ô + thêm dòng (một bản sao lưu, kiểm giờ sửa), rồi xóa từng dòng còn xóa được. → (số dòng đã
/// xóa, cảnh báo).
pub fn ghi_gop(path: &Path, g: &Gop<'_>, ly_do: LyDo<'_>) -> Kq<(usize, Vec<String>)> {
    let Gop {
        doi,
        moi,
        xoa,
        chinh,
        sao_luu,
        gio,
    } = *g;
    let mut gio = gio;
    if !doi.is_empty() || !moi.is_empty() {
        ra_soat::cap_nhat(path, doi, moi, sao_luu, gio)?;
        gio = None;
    }
    let (mut con, mut da_xoa, mut canh_bao) = (chinh.to_vec(), 0, Vec::new());
    for id in xoa {
        let i = con
            .iter()
            .position(|r| r.lay("_id").and_then(loi::gia::V::chu) == Some(id.as_str()));
        let ly = match i {
            Some(i) => ly_do(&con, &con[i])?,
            None => Some("dòng không còn trong bảng".to_string()),
        };
        if let Some(l) = ly {
            canh_bao.push(format!("Không xóa dòng {id}: {l}"));
            continue;
        }
        ra_soat::xoa(path, id, sao_luu, gio)?;
        gio = None;
        if let Some(i) = i {
            con.remove(i);
        }
        da_xoa += 1;
    }
    Ok((da_xoa, canh_bao))
}
