//! Cửa để so với bản Python (tests/test_cau_hinh_rust.py): mỗi dòng stdin là `["tên hàm", tham số…]`, trả một dòng JSON
//! `{"kq": …}` hoặc `{"loi": [tên ngoại lệ, câu]}`. Biến môi trường như lúc chạy lệnh thật (BANIN_GOC, GTDD_DATA_ROOT…).

use std::io::BufRead;
use std::path::{Path, PathBuf};

use cau_hinh::bang_tinh::{self, O};
use cau_hinh::json::{self, J, Tu};
use cau_hinh::nguon::{self, BanOcr, Nguon};
use cau_hinh::tep::{self, TuDien};
use cau_hinh::{CauHinh, Kq, Loi, ban_giao, da_lam, duong_dan, khai_bao as kb, pdf, phien, tinh_trang};

/// `tu(&[("khóa", giá trị)])`
fn tu<const N: usize>(ds: [(&str, J); N]) -> J {
    J::Tu(Tu(ds.into_iter().map(|(k, v)| (k.to_string(), v)).collect()))
}

fn dau<V>(d: &TuDien<V>, f: impl Fn(&V) -> J) -> J {
    J::Tu(Tu(d.cac().iter().map(|(k, v)| (k.clone(), f(v))).collect()))
}

fn duong(ds: &[PathBuf]) -> J {
    J::Ds(ds.iter().map(|p| J::Chu(tep::chu(p))).collect())
}

fn cac_duong(ds: Vec<(&'static str, &Path)>) -> J {
    J::Tu(Tu(ds.into_iter().map(|(k, p)| (k.to_string(), J::Chu(tep::chu(p)))).collect()))
}

fn cap(ds: &[(String, String)]) -> J {
    J::Ds(ds.iter().map(|(a, b)| J::from(vec![a.as_str(), b.as_str()])).collect())
}

fn co_the(s: String) -> Option<String> {
    Some(s).filter(|s| !s.is_empty())
}

fn ban_ocr(ds: &[BanOcr]) -> J {
    let mot = |b: &BanOcr| {
        let pdf = b
            .pdf
            .iter()
            .map(|(t, n)| (t.clone(), J::Ds(vec![J::Nguyen(i64::try_from(*n).unwrap_or(0)), J::Rong])));
        tu([
            ("phien", b.phien.as_str().into()),
            ("thu_muc", b.thu_muc.as_str().into()),
            ("json", b.json.clone().into()),
            ("pdf", J::Tu(Tu(pdf.collect()))),
        ])
    };
    J::Ds(ds.iter().map(mot).collect())
}

fn nguon_json(n: &Nguon) -> J {
    J::Ds(vec![dau(&n.ho_so, |v| v.clone().into()), cap(&n.sai), n.zip.clone().into()])
}

fn loai(v: &O) -> &'static str {
    match v {
        O::Dung(_) => "b",
        O::Nguyen(_) => "i",
        O::Thuc(_) => "f",
        O::Chu(_) => "s",
        O::Ngay(_) => "d",
    }
}

fn bam(ds: &[String]) -> String {
    let h = ban_giao::dau_ho_so(&[("x".to_string(), ds.to_vec())]);
    h.into_iter().map(|x| x.1).collect()
}

struct Goi {
    c: CauHinh,
}

struct Ts<'a>(&'a [J]);

impl<'a> Ts<'a> {
    fn j(&self, i: usize) -> &'a J {
        self.0.get(i).unwrap_or(&J::Rong)
    }
    fn oj(&self, i: usize) -> Option<&'a J> {
        self.0.get(i).filter(|v| **v != J::Rong)
    }
    fn os(&self, i: usize) -> Option<&'a str> {
        self.j(i).chu()
    }
    fn s(&self, i: usize) -> &'a str {
        self.os(i).unwrap_or_default()
    }
    fn p(&self, i: usize) -> PathBuf {
        tep::path(self.s(i))
    }
    fn op(&self, i: usize) -> Option<PathBuf> {
        self.os(i).map(tep::path)
    }
    fn ds(&self, i: usize) -> Vec<String> {
        self.j(i).ds().unwrap_or_default().iter().map(J::str).collect()
    }
    fn n(&self, i: usize) -> usize {
        match self.j(i) {
            J::Nguyen(n) => usize::try_from(*n).unwrap_or(0),
            _ => 0,
        }
    }
}

impl Goi {
    fn dd(&self, db: &str) -> Kq<duong_dan::CuaDiaBan> {
        duong_dan::cua_dia_ban(&self.c.goc_du_lieu, db)
    }

    #[allow(clippy::too_many_lines)]
    fn goi(&mut self, ham: &str, t: &Ts<'_>) -> Kq<J> {
        let c = &self.c;
        let root = c.goc_du_lieu.clone();
        let mut bao = |_: &str| {};
        Ok(match ham {
            "nap" => tu([
                ("PROJECT_ROOT", tep::chu(&c.goc_du_an).into()),
                ("DATA_ROOT", tep::chu(&root).into()),
                ("TEMPLATE_ROOT", tep::chu(&c.goc_mau).into()),
                ("LOCALITY", c.dia_ban.clone().into()),
                ("RELEASE", c.ban.phat_hanh.into()),
                ("REVIEW_ONLY", c.ban.chi_ra_soat.into()),
                ("RENAME_ONLY", c.ban.chi_doi_ten.into()),
                ("NO_OCR_ATTACHMENT", c.ban.khong_kem_ocr.into()),
                ("NO_OCR", c.ban.khong_ocr.into()),
                ("NINE_ROUTER_API_KEY", c.bien("NINE_ROUTER_API_KEY").into()),
            ]),
            "dat_dia_ban" => {
                self.c.dat_dia_ban(t.os(0))?;
                J::Rong
            }
            "duong_dan" => {
                let chung = c.duong_chung();
                let mut ra = cac_duong(chung.cac());
                let dd = self.dd(t.s(0))?;
                if let J::Tu(r) = &mut ra {
                    for (k, p) in dd.cac() {
                        r.dat(k, tep::chu(p));
                    }
                }
                ra
            }
            "can_dia_ban" => cac_duong(c.can_dia_ban()?.cac()),
            "liet_ke_dia_ban" => c.liet_ke_dia_ban(&root).into(),
            "chon_dia_ban" => c.chon_dia_ban(&root)?.into(),
            "chon_tdp" => c.chon_tdp(t.s(0), &root).into(),
            "luu_tdp" => CauHinh::luu_tdp(t.s(0), t.s(1), &root).map(|()| J::Rong)?,
            "luu_dia_ban" => CauHinh::luu_dia_ban(t.s(0), &root).map(|()| J::Rong)?,
            "luu_ten_dia_ban" => CauHinh::luu_ten_dia_ban(t.s(0), t.s(1), t.s(2), &root).map(|()| J::Rong)?,
            "thu_muc_dot" => cac_duong(duong_dan::thu_muc_dot(t.s(0), &t.p(1))?.cac()),
            "ket_qua_ocr_cu" => duong(&duong_dan::thu_muc_dot(t.s(0), &t.p(1))?.ket_qua_ocr_cu()),
            "cac_bang_ra_soat" => duong(&phien::cac_bang_ra_soat(&t.p(0))),
            "ten_bang_ra_soat" => phien::ten_bang_ra_soat(t.s(0), t.s(1)).into(),
            "ten_phien" => phien::ten_phien(t.s(0), t.s(1)).into(),
            "la_bang_chinh" => phien::la_bang_chinh(t.s(0)).into(),
            "la_bang_ra_soat" => phien::la_bang_ra_soat(t.s(0)).into(),
            "khoa_bang" => phien::khoa_bang(t.s(0)).into(),
            "don_vi_phien" => phien::don_vi_phien(&t.p(0)).into(),
            "file_bao_cao" => {
                let mut ds = phien::file_bao_cao(&t.p(0));
                ds.sort();
                duong(&ds)
            }
            "thu_muc_ngay" => tep::chu(&phien::thu_muc_ngay(&t.p(0), chrono::Local::now())).into(),
            "doc_thon" => kb::doc_thon(&t.p(0)).into(),
            "doc_to_thon" => kb::nhom_json(&kb::doc_to_thon(&t.p(0))),
            "doc_thon_cu" => kb::thon_cu_json(&kb::doc_thon_cu(&t.p(0))),
            "luu_thon" => {
                let (to, cu) = (t.oj(3).and_then(J::tu), t.oj(4).and_then(J::tu));
                kb::luu_thon(&t.ds(0), &t.p(1), &t.p(2), to, cu)?.into()
            }
            "doc_ma_xa" => c.doc_ma_xa(t.op(0).as_deref(), t.os(1)).into(),
            "luu_ma_xa" => kb::luu_ma_xa(t.s(0), &t.p(1))?.into(),
            "quy_doi_to" => c.quy_doi_to(t.os(0), t.op(1).as_deref()).into(),
            "dia_chi_2_cap" => c.dia_chi_2_cap(t.os(0), t.op(1).as_deref()).into(),
            "bang_quy_doi" => format!("{:?}", kb::bang_quy_doi(c.quy_doi_to(t.os(0), None).as_ref())?).into(),
            "dia_chi_2_cap_loi" => format!("{:?}", c.dia_chi_2_cap(t.os(0), None).as_ref().map(kb::dia_chi_2_cap_loi)).into(),
            "chuan_quy_doi_to" => kb::chuan_quy_doi_to(t.j(0))?,
            "chuan_dia_chi_2_cap" => kb::chuan_dia_chi_2_cap(t.j(0))?,
            "luu_quy_doi_to" => kb::luu_quy_doi_to(t.oj(0), &t.p(1))?.into(),
            "luu_dia_chi_2_cap" => kb::luu_dia_chi_2_cap(t.oj(0), &t.p(1))?.into(),
            "luu_ten" => kb::luu_ten(t.s(0), t.s(1), &t.p(2)).map(|(a, b)| J::from(vec![a, b]))?,
            "don_vi_ocr" => phien::don_vi_ocr(t.s(0), t.os(1), &t.ds(2))?.into(),
            "phien_ocr_cua" => phien::phien_ocr_cua(t.s(0))?.into(),
            "phien_ddk_cua" => phien::phien_ddk_cua(t.s(0))?.into(),
            "don_vi_khac_cua_phien" => phien::don_vi_khac_cua_phien(&t.p(0), t.s(1)).into(),
            "thu_muc_nguon" => tep::chu(&phien::thu_muc_nguon(t.s(0), &t.p(1))?).into(),
            "ho_so_da_ocr" => dau(&nguon::ho_so_da_ocr(t.oj(0).map(|_| t.ds(0)).as_deref(), &t.p(1))?, |v| ban_ocr(v)),
            "tinh_trang_don_vi" => {
                let d = nguon::tinh_trang_don_vi(t.s(0), &self.dd(t.s(1))?)?;
                tu([
                    ("don_vi", d.don_vi.into()),
                    ("phien", d.phien.into()),
                    ("thu_muc", tep::chu(&d.thu_muc).into()),
                    ("ho_so", dau(&d.nguon.ho_so, |v| v.clone().into())),
                    ("sai", cap(&d.nguon.sai)),
                    ("zip", d.nguon.zip.into()),
                    ("da_ocr", dau(&d.da_ocr, |v| v.clone().into())),
                    ("chua_ocr", d.chua_ocr.into()),
                    ("chua_xong", J::Tu(Tu(d.chua_xong))),
                    ("thay", dau(&d.thay, |v| v.clone().into())),
                    ("anh", dau(&d.anh, |n| (*n).into())),
                ])
            }
            "tinh_trang_ddk" => {
                let dd = self.dd(t.s(1))?;
                let d = nguon::tinh_trang_ddk(t.s(0), &dd, &c.doc_ma_xa(Some(&dd.dia_ban), t.os(1)))?;
                tu([
                    ("don_vi", d.don_vi.into()),
                    ("phien", d.phien.into()),
                    ("thu_muc", tep::chu(&d.thu_muc).into()),
                    ("ma_xa", d.ma_xa.into()),
                    ("ho_so", dau(&d.ho_so, |n| (*n).into())),
                    ("da_ocr", dau(&d.da_ocr, |v| v.clone().into())),
                    ("chua_ocr", d.chua_ocr.into()),
                    ("roi", d.roi.into()),
                    ("trong", d.trong.into()),
                ])
            }
            "thu_muc_bo_ban_do" => cac_duong(duong_dan::thu_muc_bo_ban_do(t.s(0), &t.p(1), &t.p(2)).cac()),
            "doc_bo_ban_do" => kb::doc_bo_ban_do(&t.p(0)),
            "bo_ban_do_tu" => kb::bo_ban_do_tu(t.j(0), &t.ds(1)),
            "bo_ban_do_mac_dinh" => c.bo_ban_do_mac_dinh(t.os(0), Some(&root)).map(|(a, b)| J::from(vec![a, b]))?,
            "sua_bo_ban_do" => {
                let dat = |v: &mut J| {
                    if let J::Tu(d) = v {
                        d.dat("chinh", t.s(1));
                    }
                };
                kb::sua_bo_ban_do(&t.p(0), dat)?.0
            }
            "ten_dia_ban" => {
                let ds = CauHinh::ten_dia_ban(&root);
                J::Tu(Tu(ds.into_iter().map(|(k, (a, b))| (k, J::from(vec![a, b]))).collect()))
            }
            "ten_co_dau" => {
                let (a, b) = c.ten_co_dau(t.s(0), Some(&root));
                J::from(vec![a, b])
            }
            "cap_xa" => c.cap_xa(t.s(0)).into(),
            "cap_tinh" => c.cap_tinh(t.s(0)).into(),
            "cau_hinh_app" => c.cau_hinh_app(t.s(0), Some(&root))?,
            "cau_hinh_app_tat_ca" => c.cau_hinh_app_tat_ca(Some(&root), t.os(0))?,
            "tao_dia_ban" => CauHinh::tao_dia_ban(t.s(0), t.s(1), &root, t.s(2), t.os(3))?.into(),
            "nap_cau_hinh_goi" => {
                let ds = CauHinh::nap_cau_hinh_goi(&t.p(0), &root)?;
                J::Ds(ds.into_iter().map(|(d, f)| J::Ds(vec![d.into(), f.into()])).collect())
            }
            "cau_khai_dia_ban" => c.cau_khai_dia_ban(t.s(0)).into(),
            "loi_kho_drive_da_go" => c.loi_kho_drive_da_go().into(),
            "parse_name" => {
                let x = nguon::parse_name(t.s(0));
                J::from(vec![x.ma, x.loai, x.ghi_chu, x.ly_do])
            }
            "ten_day_du" => nguon::ten_day_du(t.s(0), t.s(1)).into(),
            "ten_dich" => nguon::ten_dich(t.s(0)).into(),
            "is_ho_so_folder_name" => nguon::la_ten_thu_muc_ho_so(t.s(0)).into(),
            "ma_loai_anh" => match nguon::ma_loai_anh(t.s(0)) {
                Ok((a, b, l)) => J::from(vec![a, b, l, String::new()]),
                Err(e) => J::from(vec![String::new(), String::new(), String::new(), e]),
            },
            "ke_hoach_ghep_anh" => {
                let (nhom, sai) = nguon::ke_hoach_ghep_anh(&t.ds(0));
                let mot = |n: nguon::NhomAnh| J::Ds(vec![n.thu_muc.into(), n.ma.into(), n.loai.into(), n.anh.into()]);
                J::Ds(vec![J::Ds(nhom.into_iter().map(mot).collect()), cap(&sai)])
            }
            "phan_tich_nguon" => nguon_json(&nguon::phan_tich_nguon(&t.ds(0))),
            "sap_xep_cay" => {
                let ds = nguon::sap_xep_cay(&t.p(0))?;
                J::Ds(ds.into_iter().map(|(a, b, n)| J::Ds(vec![a.into(), b.into(), n.into()])).collect())
            }
            "inspect_pdf" => {
                let (n, loi) = pdf::inspect_pdf(&t.p(0));
                J::Ds(vec![i64::from(n).into(), loi.into()])
            }
            "tim_json_ho_so" => duong(&nguon::tim_json_ho_so(&t.p(0))),
            "safe_stem" => nguon::safe_stem(t.s(0)).into(),
            "json_lai" => {
                let v = tep::json(&t.p(0)).ok_or_else(|| Loi::GiaTri("json".to_string()))?;
                match t.j(2) {
                    J::Nguyen(_) => tep::ghi_json(&t.p(1), &v, t.n(2))?,
                    _ => tep::ghi_chu(&t.p(1), &json::ghi(&v, None, false))?,
                }
                J::Rong
            }
            "da_lam" => match da_lam::doc(c, &t.p(0), &t.p(1), &mut bao)? {
                None => J::Rong,
                Some(d) => tu([
                    ("ten", d.ten().into()),
                    ("sheet", d.sheet.as_str().into()),
                    ("ma", dau(&d.ma, |v| J::Ds(v.iter().map(da_lam::Dong::json).collect()))),
                    ("to_thua", dau(&d.to_thua, |v| J::Ds(v.iter().map(da_lam::Dong::json).collect()))),
                    ("so_dong", d.so_dong.into()),
                    ("so_dong_co_khoa", d.so_dong_co_khoa.into()),
                    ("tom_tat", d.tom_tat().into()),
                ]),
            },
            "da_lam_hay_none" => da_lam::hay_none(c, &t.p(0), &t.p(1), &mut bao)?.1.into(),
            "da_lam_khai_bao" => da_lam::doc_khai_bao(&t.p(0)).map(|(a, b)| vec![a, b]).into(),
            "da_lam_luu" => da_lam::luu_khai_bao(t.s(0), t.s(1), &t.p(2))?.into(),
            "da_lam_khoa_ma" => da_lam::khoa_ma(t.s(0)).into(),
            "ban_giao_doc" => J::Ds(ban_giao::doc(&t.p(0))?.into_iter().map(J::Tu).collect()),
            "ban_giao_theo_ma" => dau(&ban_giao::theo_ma(&ban_giao::doc(&t.p(0))?), |v| J::Tu(v.clone())),
            "ban_giao_bao_cao" => ban_giao::cac_bao_cao(&ban_giao::doc(&t.p(0))?),
            "ban_giao_dau" => {
                let o = |d: &J| d.ds().unwrap_or_default().iter().map(J::str).collect::<Vec<_>>();
                let dong: Vec<(String, Vec<String>)> = t
                    .j(0)
                    .ds()
                    .unwrap_or_default()
                    .iter()
                    .map(|d| {
                        let mut x = o(d);
                        (if x.is_empty() { String::new() } else { x.remove(0) }, x)
                    })
                    .collect();
                J::Tu(Tu(ban_giao::dau_ho_so(&dong).into_iter().map(|(k, v)| (k, v.into())).collect()))
            }
            "ban_giao_them" => {
                let ngay = t.s(3).parse().map_err(|_| Loi::GiaTri("ngày".to_string()))?;
                let dong = ban_giao::doc(&t.p(0))?;
                let ho_so = t.j(2).tu().cloned().unwrap_or_default();
                let (ds, n) = ban_giao::them_bao_cao(&dong, t.s(1), &ho_so, ngay, t.s(4), chrono::Local::now(), &ban_giao::ten_may());
                J::Ds(vec![J::Ds(ds.into_iter().map(J::Tu).collect()), n.into()])
            }
            "ban_giao_ho_so" => ban_giao::ho_so_cua_bao_cao(&t.p(0), t.j(1), t.s(2), u32::try_from(t.n(3)).unwrap_or(1))?,
            "tinh_trang" => tinh_trang::dung(c, &root, co_the(t.s(0).to_string()).as_deref())?.into(),
            "don_sao_luu" => cau_hinh::don_sao_luu(&t.p(0), t.n(1), ".xlsx", t.n(2)).into(),
            "don_thu_muc_tam_sot" => cau_hinh::don_thu_muc_tam_sot(&t.p(0), 3600).into(),
            "hang" => tu([
                ("UBND_KEYWORDS", cau_hinh::TU_KHOA_UBND.into()),
                ("LOCALITY_REGISTRY", cau_hinh::DIA_DANH_KY.into()),
                ("TESSDATA_DIR", tep::chu(&c.tessdata()).into()),
                ("COMMUNE_LEVEL", kb::CAP_XA.to_vec().into()),
                ("PROVINCE_LEVEL", kb::CAP_TINH.to_vec().into()),
                (
                    "LLM",
                    J::from(vec![
                        cau_hinh::LLM.ten,
                        cau_hinh::LLM.goc,
                        cau_hinh::LLM.bien_khoa,
                        cau_hinh::LLM.model,
                    ]),
                ),
                ("LLM_DIA_CHI", format!("{}:{}", cau_hinh::LLM.may, cau_hinh::LLM.cong).into()),
            ]),
            "xlsx" => {
                let mut wb = bang_tinh::mo(&t.p(0))?;
                let mut ra = Tu::default();
                for ten in wb.ten_sheet() {
                    let ws = wb.sheet(&ten)?;
                    let o = ws.cac_hang().iter().flat_map(|(r, h)| h.iter().map(move |(c, v)| (*r, *c, v)));
                    let chu: Vec<String> = o.map(|(r, c, v)| format!("{r},{c} {} {}", loai(v), v.str())).collect();
                    ra.dat(
                        &ten,
                        J::Ds(vec![
                            chu.len().into(),
                            bam(&chu).into(),
                            if t.n(1) > 0 { chu.into() } else { J::Rong },
                        ]),
                    );
                }
                ra.dat("", wb.cong_thuc_chua_tinh()?);
                J::Tu(ra)
            }
            "find_libreoffice" => cau_hinh::find_libreoffice().map(|p| tep::chu(&p)).into(),
            _ => return Err(Loi::GiaTri(format!("không có hàm {ham}"))),
        })
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut g = match CauHinh::nap() {
        Ok(c) => Goi { c },
        Err(e) => {
            println!(
                "{}",
                json::ghi(&tu([("loi", J::from(vec![e.ten().to_string(), e.to_string()]))]), None, false)
            );
            return Ok(());
        }
    };
    for dong in std::io::stdin().lock().lines() {
        let v = json::doc(&dong?).map_err(|e| e.0)?;
        let Some((J::Chu(ham), ts)) = v.ds().and_then(<[J]>::split_first) else {
            continue;
        };
        let ra = match g.goi(ham, &Ts(ts)) {
            Ok(kq) => tu([("kq", kq)]),
            Err(e) => tu([("loi", J::from(vec![e.ten().to_string(), e.to_string()]))]),
        };
        println!("{}", json::ghi(&ra, None, false));
    }
    Ok(())
}
