//! Cách 2 — umya-spreadsheet 3.1: chỉ điền BIEU 01 (đủ để so; hai sheet thêm không có gì khó hơn). `nguyen`: mở rồi lưu để xem tự nó mất gì.

use crate::cong_thuc::{chu_cot, dich};
use crate::du_lieu::*;
use crate::xml::Kq;
use std::io::Cursor;
use umya_spreadsheet::{Color, PatternValues, Style, Workbook};

fn mo(mau: &[u8]) -> Kq<Workbook> {
    umya_spreadsheet::reader::xlsx::read_reader(Cursor::new(mau), true)
        .map_err(|e| format!("umya không mở được mẫu: {e:?}").into())
}

fn luu(wb: &Workbook) -> Kq<Vec<u8>> {
    let mut ra = Cursor::new(Vec::new());
    umya_spreadsheet::writer::xlsx::write_writer(wb, &mut ra)
        .map_err(|e| format!("umya không ghi được: {e:?}"))?;
    Ok(ra.into_inner())
}

pub fn nguyen(mau: &[u8]) -> Kq<Vec<u8>> {
    luu(&mo(mau)?)
}

pub fn dien(mau: &[u8], ca: &Ca) -> Kq<Vec<u8>> {
    let mut wb = mo(mau)?;
    let ws = wb
        .sheet_by_name_mut(SHEET_DU_LIEU)
        .map_err(|e| format!("{e:?}"))?;
    let cot_cuoi = ws.highest_column();
    let mau: Vec<(String, Style, String)> = (1..=cot_cuoi)
        .map(|n| {
            let o = ws.cell((n, DONG_DAU));
            (
                chu_cot(n),
                ws.style((n, DONG_DAU)).clone(),
                o.map(|c| c.formula().to_string()).unwrap_or_default(),
            )
        })
        .collect();
    for (i, d) in ca.dong.iter().enumerate() {
        let so = DONG_DAU + i as u32;
        let vang = can_xem_lai(d);
        let cccd = la_cccd(d.get("I"));
        ws.row_dimension_mut(so)
            .set_height(20.25)
            .set_custom_height(true);
        for (n, (cot, kieu, f)) in mau.iter().enumerate() {
            let o = if !f.is_empty() {
                let gt = if COT_CCCD.contains(&cot.as_str()) && !cccd {
                    GiaTri::Trong
                } else {
                    GiaTri::Chu(dich(f, i as i64))
                };
                O { gt, dd: None }
            } else if cot == "A" {
                O {
                    gt: GiaTri::So((i + 1) as f64),
                    dd: None,
                }
            } else {
                o_cua_dong(cot, d)
            };
            let mut s = kieu.clone();
            if let Some(ma) = o.dd {
                s.numbering_format_mut().set_format_code(ma);
            }
            if vang {
                let p = s.fill_mut().pattern_fill_mut();
                p.set_pattern_type(PatternValues::Solid);
                let mut mau = Color::default();
                mau.set_argb_str("FFFFFF00");
                p.set_foreground_color(mau);
                p.remove_background_color();
            }
            let c = ws.cell_mut((n as u32 + 1, so));
            c.set_style(s);
            match o.gt {
                GiaTri::Trong => {
                    c.set_blank();
                }
                GiaTri::So(x) => {
                    c.set_value_number(x);
                }
                GiaTri::Chu(t) if !f.is_empty() => {
                    c.set_formula(t);
                }
                GiaTri::Chu(t) => {
                    c.set_value_string(t);
                }
            }
        }
    }
    luu(&wb)
}
