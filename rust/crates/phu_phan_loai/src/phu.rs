use xlsx::{Kq, So, loi};

use crate::kieu::co_the_ngay;
use crate::quy_chu::QuyChu;
use crate::sheet::{self, Dem};
use crate::tab;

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
    let mut so = So::mo(du_lieu)?;
    let ngay = co_the_ngay(so.kieu())?;
    let mut dem = Dem::default();
    // số xf của file, trước khi thêm kiểu mới
    let so_xf = so.kieu().so_xf();
    let cac: Vec<(usize, String)> = so
        .cac_sheet()
        .enumerate()
        .filter(|(_, s)| s.la_sheet() && s.ten() != tab::TEN)
        .map(|(i, s)| (i, s.phan().to_string()))
        .collect();
    for (i, phan) in cac {
        let x = so.doc_xml_sheet(i)?;
        sheet::kiem_kieu(&x, &phan, so_xf)?;
        sheet::kiem_cot(&x, &phan)?;
        if let Some(moi) = sheet::phu(&x, &phan, qc, &ngay, &mut so, &mut dem)? {
            so.thay_xml_sheet(i, moi)?;
        }
    }
    let t = tab::dung(qc, &dem.co, so.kieu_mut())?;
    thay_tab(&mut so, t)?;
    let kq = KetQua {
        o: dem.o,
        thua: dem.co.len(),
        thieu: qc.can.len() - dem.co.len(),
        ho_so: dem.co_hs.len(),
    };
    Ok((so.xong()?, kq))
}

/// Bỏ tab quy chủ cũ nếu có, thêm tab mới ở cuối; như openpyxl: mở file là tính lại mọi công thức.
fn thay_tab(so: &mut So<'_>, noi_dung: String) -> Kq<()> {
    let ten = |s: xlsx::ThongTinSheet<'_>| s.ten() == tab::TEN;
    if so.cac_sheet().filter(|s| ten(*s)).count() > 1 {
        return loi("hai tab quy chủ cũ");
    }
    let vi_tri = so.cac_sheet().position(ten);
    if let Some(i) = vi_tri {
        so.xoa_sheet(i)?;
    }
    // openpyxl thêm số vào tên khi trùng không phân biệt hoa thường
    if so.cac_sheet().any(|s| s.ten().to_lowercase() == tab::TEN.to_lowercase()) {
        return loi("đã có tab trùng tên tab quy chủ khác hoa thường");
    }
    so.them_sheet_xml(tab::TEN, noi_dung)?;
    so.dat_tinh_lai();
    Ok(())
}
