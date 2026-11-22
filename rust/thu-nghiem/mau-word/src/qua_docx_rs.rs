//! Cách 2 — docx-rs 0.4: mở mẫu thành mô hình của thư viện rồi dựng lại file. `nguyen` để xem tự nó mất gì.

use crate::chu::{Don, gon};
use crate::xml::Kq;
use docx_rs::{
    DocumentChild, Docx, Paragraph, ParagraphChild, RunChild, TableCellContent, TableChild,
    TableRowChild, read_docx,
};
use std::io::Cursor;

fn luu(d: Docx) -> Kq<Vec<u8>> {
    let mut ra = Cursor::new(Vec::new());
    d.build().pack(&mut ra)?;
    Ok(ra.into_inner())
}

pub fn nguyen(b: &[u8]) -> Kq<Vec<u8>> {
    luu(read_docx(b).map_err(|e| format!("docx-rs không mở được: {e:?}"))?)
}

fn thay(p: &mut Paragraph, dl: &[(&str, String)]) {
    for c in &mut p.children {
        let ParagraphChild::Run(r) = c else { continue };
        for x in &mut r.children {
            if let RunChild::Text(t) = x {
                for (k, v) in dl {
                    t.text = t.text.replace(k, v);
                }
            }
        }
    }
}

/// Chỉ vài ô — đủ để xem file docx-rs dựng lại có giữ bố cục không.
pub fn don(mau: &[u8], d: &Don) -> Kq<Vec<u8>> {
    let mut doc = read_docx(mau).map_err(|e| format!("docx-rs không mở được: {e:?}"))?;
    let dl = [
        ("{{HO_TEN}}", gon(d.get("ho_ten")).to_uppercase()),
        ("{{SO_CCCD}}", gon(d.get("cccd"))),
        ("{{DIA_CHI_CHU}}", gon(d.get("dia_chi"))),
        ("{{DIA_DANH}}", gon(d.get("dia_danh"))),
    ];
    for c in &mut doc.document.children {
        match c {
            DocumentChild::Paragraph(p) => thay(p, &dl),
            DocumentChild::Table(t) => {
                for TableChild::TableRow(r) in &mut t.rows {
                    for TableRowChild::TableCell(c) in &mut r.cells {
                        for x in &mut c.children {
                            if let TableCellContent::Paragraph(p) = x {
                                thay(p, &dl);
                            }
                        }
                    }
                }
            }
            _ => {}
        }
    }
    luu(doc)
}
