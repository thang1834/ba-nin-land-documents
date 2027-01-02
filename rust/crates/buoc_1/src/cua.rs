//! Cửa JSON: một ca (cùng dạng với `ca/py_b1.py`) → kết quả JSON để so với bản Python. Dùng cho `cargo test` và ví dụ `so_json`.
//!
//! Đường dẫn trong ca là đường dẫn POSIX đã chuẩn (như `str(Path(x))` trên Linux): tên file = phần sau "/" cuối.

use loi::thon::{Nhom, ThonCu};
use loi::{Kq, Loi};

use crate::doc::{Doc, SheetVao, TepVao};
use crate::gia::O;
use crate::j::J;
use crate::phan_loai::{DaXuLyDoc, DaXuLyVao, QuyChu, VaoPhanLoai, ket_thuc, phan_loai};
use crate::tach::{LocChu, VaoTach, chay_tach};
use crate::{DA_XU_LY_SHEET_DEFAULT, DanhMuc, Ra, Thoat};

const KHONG_DOC: Loi = Loi::KhongChac("ca không đọc được");

fn ten_file(p: &str) -> String {
    p.rsplit('/').next().unwrap_or(p).to_string()
}

fn chu(j: Option<&J>) -> Option<String> {
    j.and_then(J::chu).map(str::to_string)
}

fn ds_chu(j: &J) -> Kq<Vec<String>> {
    j.ds().iter().map(|x| x.chu().map(str::to_string).ok_or(KHONG_DOC)).collect()
}

fn sheets(j: &J) -> Kq<Vec<SheetVao>> {
    j.ds()
        .iter()
        .map(|s| {
            let dong = s
                .lay("dong")
                .map(J::ds)
                .unwrap_or_default()
                .iter()
                .map(|d| d.ds().iter().map(O::tu_j).collect::<Kq<Vec<O>>>())
                .collect::<Kq<Vec<_>>>()?;
            Ok(SheetVao {
                ten: chu(s.lay("ten")).ok_or(KHONG_DOC)?,
                an: matches!(s.lay("an"), Some(J::Bool(true))),
                dong,
            })
        })
        .collect()
}

fn tep(duong_dan: &str, j: &J) -> Kq<TepVao> {
    let doc = if let Some(e) = chu(j.lay("loi")) {
        Doc::LoiChay(e)
    } else if let Some(e) = chu(j.lay("thoat")) {
        Doc::Thoat(e)
    } else {
        Doc::Duoc {
            nhat_ky: j.lay("nhat_ky_doc").map(J::cap).unwrap_or_default().to_vec(),
            sheets: sheets(j.lay("sheets").ok_or(KHONG_DOC)?)?,
        }
    };
    Ok(TepVao {
        ten: ten_file(duong_dan),
        duong_dan: duong_dan.to_string(),
        in_doc: j.lay("in_doc").map(ds_chu).transpose()?.unwrap_or_default(),
        doc,
    })
}

/// {khóa: [chuỗi]}
fn nhom(j: &J) -> Kq<Nhom> {
    j.cap().iter().map(|(k, v)| Ok((k.clone(), ds_chu(v)?))).collect()
}

fn thon_cu(j: &J) -> Kq<ThonCu> {
    j.cap().iter().map(|(k, v)| Ok((k.clone(), nhom(v)?))).collect()
}

pub fn danh_muc(j: &J) -> Kq<DanhMuc> {
    Ok(DanhMuc(
        j.cap()
            .iter()
            .map(|(k, v)| Ok((k.clone(), v.chu().ok_or(KHONG_DOC)?.to_string())))
            .collect::<Kq<_>>()?,
    ))
}

fn thoat_j(kq: &mut J, t: Option<&Thoat>) {
    match t {
        None => kq.dat("ma", J::Int(0)),
        Some(Thoat::Loi(c)) => {
            kq.dat("ma", J::Int(1));
            kq.dat("loi", c.as_str());
        }
        Some(Thoat::Hong(l)) => {
            kq.dat("ma", J::Int(1));
            kq.dat("hong", *l);
        }
    }
}

fn khung() -> J {
    J::Dict(vec![("ma".into(), J::Int(0)), ("loi".into(), J::Null), ("hong".into(), J::Null)])
}

fn chay_phan_loai(ca: &J, dm: &DanhMuc) -> Kq<J> {
    let t = ca.lay("tham_so").ok_or(KHONG_DOC)?;
    let tep_j = ca.lay("tep").ok_or(KHONG_DOC)?;
    let lay_tep = |k: &str| -> Kq<Option<TepVao>> {
        match chu(t.lay(k)) {
            None => Ok(None),
            Some(p) => Ok(Some(tep(&p, tep_j.lay(&p).ok_or(KHONG_DOC)?)?)),
        }
    };
    let da_xu_ly = match chu(t.lay("da_xu_ly")) {
        None => None,
        Some(p) => {
            let d = ca.lay("da_xu_ly").ok_or(KHONG_DOC)?;
            let doc = if let Some(e) = chu(d.lay("loi_sheet")) {
                DaXuLyDoc::KhongCoSheet(e)
            } else if let Some(e) = chu(d.lay("loi")) {
                DaXuLyDoc::Loi(e)
            } else {
                let to_thua = d
                    .lay("to_thua")
                    .map(J::cap)
                    .unwrap_or_default()
                    .iter()
                    .map(|(k, ds)| {
                        let h = ds
                            .ds()
                            .iter()
                            .map(|x| {
                                Ok((
                                    O::tu_j(x.lay("dong").unwrap_or(&J::Null))?,
                                    O::tu_j(x.lay("dia_chi").unwrap_or(&J::Null))?,
                                ))
                            })
                            .collect::<Kq<Vec<_>>>()?;
                        Ok((k.clone(), h))
                    })
                    .collect::<Kq<Vec<_>>>()?;
                DaXuLyDoc::Duoc {
                    to_thua,
                    so_dong_co_khoa: d.lay("so_dong_co_khoa").and_then(J::so).ok_or(KHONG_DOC)?,
                    nhat_ky: d.lay("nhat_ky_doc").map(J::cap).unwrap_or_default().to_vec(),
                }
            };
            let in_doc = d.lay("in_doc").map(ds_chu).transpose()?.unwrap_or_default();
            Some(DaXuLyVao {
                ten: ten_file(&p),
                duong_dan: p,
                in_doc,
                doc,
            })
        }
    };
    let out_dir = chu(t.lay("out_dir")).unwrap_or_else(|| "ra".into());
    let log_dir = chu(t.lay("log_dir")).unwrap_or_else(|| "ra".into());
    let v = VaoPhanLoai {
        moi: lay_tep("moi")?.ok_or(KHONG_DOC)?,
        cu: lay_tep("cu")?,
        da_xu_ly,
        da_xu_ly_sheet: chu(t.lay("da_xu_ly_sheet")).unwrap_or_else(|| DA_XU_LY_SHEET_DEFAULT.into()),
        tdp: chu(t.lay("tdp")),
        dot: chu(t.lay("dot")).unwrap_or_else(|| "phien_1".into()),
        thoi_gian: chu(ca.lay("thoi_gian")).unwrap_or_else(|| "2026-11-23T08:00:00".into()),
        file_ra: format!("{out_dir}/PHAN_LOAI_DAT.xlsx"),
        file_nhat_ky: format!("{log_dir}/phan_loai.json"),
    };
    let mut kq = phan_loai(&v, dm)?;
    let mut ra = khung();
    let co_so = kq.thoat.is_none() && kq.so.is_some();
    if co_so {
        let quy_chu = match chu(ca.lay("nhat_ky_quy_chu")) {
            None => None,
            Some(nk) => {
                let q = ca.lay("quy_chu").ok_or(KHONG_DOC)?;
                Some(if q.lay("loi").is_some() {
                    Err("RuntimeError")
                } else {
                    Ok(QuyChu {
                        ten_nhat_ky: ten_file(&nk),
                        o: q.lay("o").and_then(J::so).ok_or(KHONG_DOC)?,
                        thua: q.lay("thua").and_then(J::so).ok_or(KHONG_DOC)?,
                        thieu: q.lay("thieu").map(ds_chu).transpose()?.unwrap_or_default(),
                    })
                })
            }
        };
        ket_thuc(&v, &mut kq, quy_chu);
    }
    thoat_j(&mut ra, kq.thoat.as_ref());
    ra.dat("in", kq.ra.chu.as_str());
    ra.dat(
        "so",
        if co_so {
            J::List(kq.so.iter().flatten().map(crate::trang::Trang::j).collect())
        } else {
            J::Null
        },
    );
    ra.dat("nhat_ky", if kq.thoat.is_none() { kq.nhat_ky.clone() } else { J::Null });
    Ok(ra)
}

fn chay_tach_ca(ca: &J, dm: &DanhMuc) -> Kq<J> {
    let theo_cu = matches!(ca.lay("theo_cu"), Some(J::Bool(true)));
    let loc = match chu(ca.lay("loc_chu")) {
        None => None,
        Some(s) => Some(LocChu::doc(&s).ok_or(KHONG_DOC)?),
    };
    let nguon = match ca.lay("nguon_doc") {
        None | Some(J::Null) => None,
        Some(j) => Some(sheets(j)?),
    };
    let v = VaoTach {
        nguon,
        to_thon: nhom(ca.lay("to_thon").unwrap_or(&J::Null))?,
        thon_cu: thon_cu(ca.lay("thon_cu").unwrap_or(&J::Null))?,
        thon: ca.lay("thon").map(ds_chu).transpose()?.unwrap_or_default(),
        theo_cu,
        loc,
        ban_phat_hanh: matches!(ca.lay("ban_phat_hanh"), Some(J::Bool(true))),
        cap_xa: chu(ca.lay("cap_xa")).unwrap_or_default(),
        thu_muc_ra: if theo_cu { "ra/theo_thon_cu" } else { "ra/theo_thon" }.into(),
    };
    let mut r = Ra::default();
    let (tep, thoat) = chay_tach(&v, dm, &mut r)?;
    let mut ra = khung();
    thoat_j(&mut ra, thoat.as_ref());
    ra.dat("in", r.chu.as_str());
    let tep: Vec<J> = tep
        .iter()
        .map(|t| {
            J::Dict(vec![
                ("ten".into(), t.ten_file.as_str().into()),
                ("so".into(), J::List(t.so.iter().map(crate::trang::Trang::j).collect())),
            ])
        })
        .collect();
    ra.dat("tep", J::List(tep));
    Ok(ra)
}

/// Chạy một ca. `danh_muc`: danh mục loại đất (ca có khóa "danh_muc" thì dùng của ca).
pub fn goi(ca: &J, danh_muc: &DanhMuc) -> Kq<J> {
    let rieng = ca.lay("danh_muc").map(self::danh_muc).transpose()?;
    let dm = rieng.as_ref().unwrap_or(danh_muc);
    match ca.lay("lenh").and_then(J::chu) {
        Some("phan_loai") => chay_phan_loai(ca, dm),
        Some("tach") => chay_tach_ca(ca, dm),
        _ => Err(KHONG_DOC),
    }
}
