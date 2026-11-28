//! `SoXlsx` + `mo_so` + `danh_dau_da_thu` trên bảng ô của sổ đã nạp (như `openpyxl.load_workbook`): mỗi sheet là một [`SheetRa`]
//! (giá trị ô từ dòng 1 đủ `max_row` dòng, ô định dạng "@", danh sách chọn). Đọc / ghi file là việc của nơi gọi (crate `xlsx`).

use std::collections::HashMap;

use loi::py;

use crate::cot::{CHECK_COLUMN, KHOA, KIEM_TRA_MAU, OCR_SHEET, TEXT_FORMAT_COLS, TRACKER_SHEET, chu_cot, cong_thuc_dong};
use crate::danh_dau::{KqDanhDau, SoDanhDau, ThamSo, cot_ho_so, danh_dau};
use crate::ghi::{SheetRa, Vung, ghi_tab};
use crate::khung::Khung;
use crate::loi::{Kq, Loi, khong_chac};
use crate::o::{O, chuan_so, s};
use crate::tu::Tu;

/// Sheet thửa đã nạp: vị trí trong sổ, {tiêu đề: cột}, {Mã tờ-thửa: dòng}.
#[derive(Debug, Clone, PartialEq)]
struct Tab {
    so: usize,
    hm: HashMap<String, usize>,
    row_of: Tu<usize>,
}

/// Sổ đã nạp để sửa từng ô.
#[derive(Debug, Clone, PartialEq)]
pub struct SoBang {
    pub sheet: Vec<SheetRa>,
    tab: [Option<Tab>; 2],
}

/// `_doc_tab(ws)` → ({tiêu đề: cột}, {Mã tờ-thửa: dòng}).
fn doc_tab(ws: &SheetRa, so: usize) -> Kq<Tab> {
    let mut hm = HashMap::new();
    if let Some(r) = ws.o.first() {
        for (i, v) in r.iter().enumerate() {
            if !v.trong_hoac_rong() {
                hm.insert(s(v), i + 1);
            }
        }
    }
    let Some(&c) = hm.get(KHOA) else {
        return Err(Loi::KeyError(format!(
            "Sheet \"{}\" của sổ không có cột \"Mã tờ-thửa\" ở dòng 1 — đặt lại tiêu đề, hoặc lấy bản trong theo_doi/sao_luu/",
            ws.ten
        )));
    };
    let mut row_of = Tu::new();
    for r in 2..=ws.so_dong() {
        let v = ws.doc(r, c);
        if !v.trong_hoac_rong() {
            row_of.dat(chuan_so(v), r);
        }
    }
    Ok(Tab { so, hm, row_of })
}

fn vi_tri(tab: &str) -> Kq<usize> {
    [TRACKER_SHEET, OCR_SHEET]
        .iter()
        .position(|t| *t == tab)
        .ok_or_else(|| Loi::KeyError(tab.to_string()))
}

impl SoBang {
    /// `mo_so(path)` + `SoXlsx(…)` trừ phần kiểm cột của `danh_dau_da_thu` (xem [`danh_dau_da_thu`]).
    pub fn mo(sheet: Vec<SheetRa>, ten_file: &str) -> Kq<SoBang> {
        let so = SoBang::mo_theo_doi(sheet, ten_file)?;
        so.mo_ocr()
    }

    fn mo_theo_doi(sheet: Vec<SheetRa>, ten_file: &str) -> Kq<SoBang> {
        let Some(i) = sheet.iter().position(|w| w.ten == TRACKER_SHEET) else {
            return Err(Loi::KeyError(format!("Sổ {ten_file} không có sheet \"{TRACKER_SHEET}\"")));
        };
        let t = sheet.get(i).map(|w| doc_tab(w, i)).transpose()?;
        Ok(SoBang { sheet, tab: [t, None] })
    }

    fn mo_ocr(mut self) -> Kq<SoBang> {
        if let Some(i) = self.sheet.iter().position(|w| w.ten == OCR_SHEET) {
            let t = self.sheet.get(i).map(|w| doc_tab(w, i)).transpose()?;
            self.tab[1] = t;
        }
        Ok(self)
    }

    fn tab(&self, tab: &str) -> Kq<(&SheetRa, &Tab)> {
        let t = self
            .tab
            .get(vi_tri(tab)?)
            .and_then(Option::as_ref)
            .ok_or_else(|| Loi::KeyError(tab.to_string()))?;
        let ws = self.sheet.get(t.so).ok_or_else(|| Loi::KeyError(tab.to_string()))?;
        Ok((ws, t))
    }

    /// `dat_o(ws, hm, r, cot, v)`
    fn dat_o(ws: &mut SheetRa, hm: &HashMap<String, usize>, r: usize, cot: &str, v: &O) -> Kq<()> {
        let c = *hm.get(cot).ok_or_else(|| Loi::KeyError(cot.to_string()))?;
        ws.dat(
            r,
            c,
            if matches!(v, O::Chu(x) if x.is_empty()) {
                O::Trong
            } else {
                v.clone()
            },
        );
        if TEXT_FORMAT_COLS.contains(&cot) {
            ws.kieu_mut(r, c).dinh_dang = Some("@");
        }
        Ok(())
    }

    /// Bảng ô ra: các sheet theo thứ tự sau khi sửa.
    pub fn ra(self) -> Vec<SheetRa> {
        self.sheet
    }
}

impl SoDanhDau for SoBang {
    fn tab_cua(&self, k: &str) -> Option<&'static str> {
        [TRACKER_SHEET, OCR_SHEET]
            .into_iter()
            .zip(&self.tab)
            .find(|(_, t)| t.as_ref().is_some_and(|t| t.row_of.co(k)))
            .map(|x| x.0)
    }

    fn cac_khoa(&self) -> Vec<String> {
        self.tab[0].as_ref().map(|t| t.row_of.keys().cloned().collect()).unwrap_or_default()
    }

    fn cac_gia_tri(&self, cot: &str) -> Vec<O> {
        let Ok((ws, t)) = self.tab(TRACKER_SHEET) else { return Vec::new() };
        match t.hm.get(cot) {
            Some(&c) => (2..=ws.so_dong()).map(|r| ws.doc(r, c).clone()).collect(),
            None => Vec::new(),
        }
    }

    fn co_cot(&self, tab: &str, cot: &str) -> bool {
        self.tab(tab).is_ok_and(|(_, t)| t.hm.contains_key(cot))
    }

    fn doc(&self, tab: &str, k: &str, cot: &str) -> Kq<&O> {
        let (ws, t) = self.tab(tab)?;
        let r = *t.row_of.lay(k).ok_or_else(|| Loi::KeyError(k.to_string()))?;
        let c = *t.hm.get(cot).ok_or_else(|| Loi::KeyError(cot.to_string()))?;
        Ok(ws.doc(r, c))
    }

    fn ghi(&mut self, tab: &str, k: &str, cot: &str, v: &O) -> Kq<()> {
        let t = self
            .tab
            .get(vi_tri(tab)?)
            .and_then(Option::as_ref)
            .ok_or_else(|| Loi::KeyError(tab.to_string()))?;
        let r = *t.row_of.lay(k).ok_or_else(|| Loi::KeyError(k.to_string()))?;
        let ws = self.sheet.get_mut(t.so).ok_or_else(|| Loi::KeyError(tab.to_string()))?;
        SoBang::dat_o(ws, &t.hm, r, cot, v)
    }

    fn them(&mut self, k: &str, gia_tri: &Tu<O>) -> Kq<()> {
        if self.tab[1].is_none() {
            let i = self.sheet.iter().position(|w| w.ten == TRACKER_SHEET).map_or(0, |i| i + 1);
            let ws = ghi_tab(
                OCR_SHEET,
                &Khung {
                    cot: Vec::new(),
                    so_dong: 0,
                },
            )?;
            let t = doc_tab(&ws, i)?;
            self.sheet.insert(i.min(self.sheet.len()), ws);
            for x in self.tab.iter_mut().flatten() {
                if x.so >= i {
                    x.so += 1;
                }
            }
            self.tab[1] = Some(t);
        }
        let Some(t) = self.tab[1].as_mut() else {
            return khong_chac("sheet HỒ SƠ OCR");
        };
        let ws = self.sheet.get_mut(t.so).ok_or(Loi::KhongChac("sheet HỒ SƠ OCR"))?;
        let c_stt = *t.hm.get("STT").ok_or_else(|| Loi::KeyError("STT".to_string()))?;
        let mut stt: i64 = 0;
        for (_, &rr) in t.row_of.iter() {
            let v = ws.doc(rr, c_stt);
            let x = v.str_py();
            if v.la_rong() || !that_py(v) || !py::isdigit(&x) {
                continue;
            }
            let n = match v {
                O::Nguyen(n) => *n,
                _ => py::so_nguyen(&x).ok_or(Loi::KhongChac("int() của chữ số đặc biệt"))?,
            };
            stt = stt.max(n);
        }
        let mut gt: Tu<O> = Tu::new();
        gt.dat("STT".to_string(), O::Nguyen(stt + 1));
        for (c, v) in gia_tri.iter() {
            gt.dat(c.clone(), v.clone());
        }
        // _them_dong
        let r = ws.so_dong() + 1;
        for (c, v) in gt.iter() {
            if t.hm.contains_key(c.as_str()) && !v.trong_hoac_rong() {
                SoBang::dat_o(ws, &t.hm, r, c, v)?;
            }
        }
        if let Some(&c) = t.hm.get(CHECK_COLUMN) {
            let hm = &t.hm;
            let ct = cong_thuc_dong(KIEM_TRA_MAU, r, &|ten: &str| hm.get(ten).map(|&i| chu_cot(i)))?;
            ws.dat_cong_thuc(r, c, ct);
        }
        for dv in &mut ws.chon {
            let mut v = dv.vung.clone();
            v.sort_by_key(|x| (x.cot_dau, x.dong_dau, x.cot_cuoi, x.dong_cuoi));
            let Some(dau) = v.first() else {
                return khong_chac("danh sách chọn không có vùng");
            };
            dv.them(Vung::o(dau.cot_dau, r));
        }
        t.row_of.dat(k.to_string(), r);
        Ok(())
    }
}

/// `v or ''` có giá trị (truthiness) cho ô số thứ tự.
fn that_py(v: &O) -> bool {
    match v {
        O::Trong => false,
        O::Chu(x) => !x.is_empty(),
        O::Nguyen(n) => *n != 0,
        O::Thuc(x) => *x != 0.0,
        O::Bool(b) => *b,
        _ => true,
    }
}

/// `danh_dau_da_thu` không có phần file: nạp sổ (`mo_so`), kiểm cột của loại (SoCauTrucCu), `danh_dau` trên [`SoBang`]
/// → (kết quả, có ô nào được ghi — có thì nơi gọi sao lưu và ghi file, sổ sau khi sửa).
pub fn danh_dau_da_thu(sheet: Vec<SheetRa>, ten_file: &str, ts: &ThamSo) -> Kq<(KqDanhDau, bool, SoBang)> {
    let so = SoBang::mo_theo_doi(sheet, ten_file)?;
    let thieu: Vec<&str> = cot_ho_so(ts.loai_ddk)
        .into_iter()
        .filter(|c| !so.co_cot(TRACKER_SHEET, c))
        .collect();
    if !thieu.is_empty() {
        return Err(Loi::CauTrucCu(format!(
            "Sổ theo dõi còn cấu trúc cũ (chưa có cột {}) — chạy Bước 2 một lần để chuyển sổ sang cấu trúc mới rồi chạy lại Bước 5",
            thieu.join(", ")
        )));
    }
    let mut so = so.mo_ocr()?;
    let (kq, sua) = danh_dau(&mut so, ts)?;
    Ok((kq, sua, so))
}
