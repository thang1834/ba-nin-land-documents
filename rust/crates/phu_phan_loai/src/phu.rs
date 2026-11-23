use quick_xml::events::Event;

use crate::goi::Goi;
use crate::kieu::Kieu;
use crate::loi::{Kq, loi};
use crate::quy_chu::QuyChu;
use crate::sheet::{self, ChuO, Dem};
use crate::so_lam_viec::So;
use crate::{tab, xml};

/// Số ô quy chủ, số thửa quy chủ có trong file, số mã quy chủ không thấy, số thửa có hồ sơ thấy trong file.
#[derive(Debug, PartialEq, Eq)]
pub struct KetQua {
    pub o: usize,
    pub thua: usize,
    pub thieu: usize,
    pub ho_so: usize,
}

impl KetQua {
    /// Như json.dumps của bản Python.
    pub fn json(&self) -> String {
        format!(
            r#"{{"o": {}, "thua": {}, "thieu": {}, "ho_so": {}}}"#,
            self.o, self.thua, self.thieu, self.ho_so
        )
    }
}

/// Byte xlsx Bước 1 + quy chủ → (byte xlsx đã phủ, số liệu).
pub fn phu(du_lieu: &[u8], qc: &QuyChu) -> Kq<(Vec<u8>, KetQua)> {
    let mut g = Goi::mo(du_lieu)?;
    let so = So::doc(&mut g)?;
    let Some(p_kieu) = so.phan("styles") else {
        return loi("gói xlsx không có styles.xml");
    };
    let mut kieu = Kieu::doc(g.doc(&p_kieu)?)?;
    let chung = match so.phan("sharedStrings") {
        Some(p) if g.co(&p) => chuoi_chung(&g.doc(&p)?)?,
        _ => Vec::new(),
    };
    let mut dem = Dem::default();
    for s in so.worksheets(tab::TEN) {
        let x = g.doc(&s.phan)?;
        sheet::kiem_kieu(&x, &s.phan, kieu.so_xf())?;
        if let Some(moi) = sheet::phu(&x, &s.phan, qc, &chung, &mut kieu, &mut dem)? {
            g.thay(&s.phan, moi);
        }
    }
    let t = tab::dung(qc, &dem.co, &mut kieu)?;
    so.thay_tab(&mut g, tab::TEN, t)?;
    g.thay(&p_kieu, kieu.xong());
    let kq = KetQua {
        o: dem.o,
        thua: dem.co.len(),
        thieu: qc.can.len() - dem.co.len(),
        ho_so: dem.co_hs.len(),
    };
    Ok((g.xong(du_lieu.len())?, kq))
}

const NS: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";

/// Bảng sharedStrings (openpyxl bỏ 'x005F_' trong chuỗi).
fn chuoi_chung(x: &str) -> Kq<Vec<ChuO>> {
    let mut d = xml::doc(x, 0);
    let mut ds = Vec::new();
    let mut dau_si = 0;
    loop {
        let (dau, e, den) = d.tiep()?;
        let het = match e {
            Event::Eof => return Ok(ds),
            Event::Start(e) if e.name().as_ref() == "sst" && xml::thuoc_tinh(&e, "xmlns")?.as_deref() != Some(NS) => {
                return loi("sharedStrings.xml: không gian tên lạ");
            }
            Event::Start(e) if e.name().as_ref() == "si" => {
                dau_si = dau;
                false
            }
            Event::Empty(e) if e.name().as_ref() == "si" => {
                dau_si = dau;
                true
            }
            Event::End(e) => e.name().as_ref() == "si",
            _ => false,
        };
        if het {
            let mut c = sheet::chu_o(&xml::cay(&x[dau_si..den])?);
            c.chu = c.chu.replace("x005F_", "");
            ds.push(c);
        }
    }
}
