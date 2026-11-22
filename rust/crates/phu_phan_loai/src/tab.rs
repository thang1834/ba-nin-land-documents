//! Tab "Quy chủ trên bản đồ": mọi thửa đã quy chủ, kể cả thửa không thấy trong file và thửa ngoài danh sách phân loại.

use std::collections::HashSet;

use serde_json::{Map, Value};

use crate::kieu::{Kieu, Phong};
use crate::loi::{Kq, loi};
use crate::quy_chu::{COT_MA, COT_SUA, OMoi, QuyChu, chu_json};
use crate::sheet::{ghi_o, ten_o};

pub const TEN: &str = "Quy chủ trên bản đồ";
const LUC: &str = "Thời điểm";
const CO: &str = "Có";
const KHONG_THAY: &str = "Không thấy trong file";
const NGOAI: &str = "Ngoài danh sách phân loại";
const COT: [&str; 6] = [COT_MA, COT_SUA[0], COT_SUA[1], COT_SUA[2], "Sửa lúc", "Trong danh sách phân loại"];
const RONG: [u32; 6] = [14, 30, 30, 40, 20, 26];

/// XML của tab; `co`: mã quy chủ thấy trong file.
pub fn dung(qc: &QuyChu, co: &HashSet<String>, kieu: &mut Kieu) -> Kq<String> {
    let mut ds: Vec<(&str, &Map<String, Value>, &str)> = Vec::new();
    ds.extend(
        qc.can
            .iter()
            .map(|(m, d)| (m.as_str(), d, if co.contains(m) { CO } else { KHONG_THAY })),
    );
    ds.extend(qc.ngoai.iter().map(|(m, d)| (m.as_str(), d, NGOAI)));
    ds.sort_by(|a, b| (a.0, a.2).cmp(&(b.0, b.2)));
    // sorted() của Python so cả bảng giá trị khi trùng mã: khác nhau thì TypeError
    if ds.windows(2).any(|w| w[0].0 == w[1].0 && w[0].1 != w[1].1) {
        return loi("quy chủ: một mã vừa trong vừa ngoài danh sách");
    }

    let mut x = String::from(concat!(
        r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>"#,
        "\n",
        r#"<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">"#,
        r#"<sheetPr><outlinePr summaryBelow="1" summaryRight="1"/><pageSetUpPr/></sheetPr>"#
    ));
    x.push_str(&format!(r#"<dimension ref="A1:F{}"/>"#, ds.len() + 1));
    x.push_str(concat!(
        r#"<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>"#,
        r#"<selection pane="bottomLeft" activeCell="A1" sqref="A1"/></sheetView></sheetViews>"#,
        r#"<sheetFormatPr baseColWidth="8" defaultRowHeight="15"/><cols>"#
    ));
    let trang = kieu.lay(None, false, Phong::Giu)?;
    for (j, r) in (1..).zip(RONG) {
        x.push_str(&format!(
            r#"<col width="{r}" customWidth="1" style="{trang}" min="{j}" max="{j}"/>"#
        ));
    }
    x.push_str("</cols><sheetData>");
    let dam = kieu.lay(None, false, Phong::Dam)?;
    hang(&mut x, 1, COT.map(str::to_string), Some(dam))?;
    for (i, (ma, d, trong)) in (2..).zip(ds) {
        let o = [
            ma.to_string(),
            chu_json(d.get(COT_SUA[0]))?,
            chu_json(d.get(COT_SUA[1]))?,
            chu_json(d.get(COT_SUA[2]))?,
            chu_json(d.get(LUC))?,
            trong.to_string(),
        ];
        hang(&mut x, i, o, None)?;
    }
    x.push_str(r#"</sheetData><pageMargins left="0.75" right="0.75" top="1" bottom="1" header="0.5" footer="0.5"/></worksheet>"#);
    Ok(x)
}

fn hang(x: &mut String, so: u32, o: [String; 6], kieu: Option<usize>) -> Kq<()> {
    x.push_str(&format!(r#"<row r="{so}">"#));
    for (c, v) in (1..).zip(o) {
        if !v.is_empty() {
            ghi_o(x, &ten_o(c, so), kieu, Some(&OMoi::tu(&v)?));
        }
    }
    x.push_str("</row>");
    Ok(())
}
