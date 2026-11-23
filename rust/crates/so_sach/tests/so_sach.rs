//! Vòng tạo → đọc → sửa → xóa → nối của bảng rà soát, nhật ký quy chủ. Trùng bản Python từng ô thì kiểm ở tests/test_so_sach_rust.py.

#![allow(clippy::unwrap_used, clippy::panic)]

use std::path::PathBuf;

use loi::gia::{Tu, V};
use so_sach::{Loi, quy_chu, ra_soat};

fn thu_muc(ten: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("so_sach_{ten}_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

fn dong(ds: &[(&'static str, V)]) -> Tu {
    let mut t = Tu::default();
    for (k, v) in ds {
        t.dat(k, v.clone());
    }
    t
}

fn mau(i: u32) -> Tu {
    dong(&[
        ("_id", V::from(format!("AB {i:06}#1").as_str())),
        ("_ma_ho_so", V::from(format!("AB {i:06}").as_str())),
        ("_file_gcn", V::from("a.pdf")),
        ("_file_gt", V::from("b.pdf")),
        ("_issues", V::Ds(vec![V::from("chữ viết tay không chắc")])),
        ("C", V::from("AB 000001")),
        ("D", ra_soat::ngay(2015, 2, 3).unwrap()),
        ("H", V::from("Nguyễn Văn Giả")),
        ("J", V::from("1960")),
        ("AA", V::Thuc(12.5)),
    ])
}

#[test]
fn vong_bang_ra_soat() {
    let d = thu_muc("ra_soat");
    let f = d.join("ra_soat.xlsx");
    ra_soat::tao(&f, None, &[mau(1), mau(2), mau(3)], &[], &[]).unwrap();
    let rows = ra_soat::doc(&f, true).unwrap();
    assert_eq!(rows.len(), 3);
    let r = &rows[0];
    assert_eq!(r.lay("D").and_then(V::ngay), ra_soat::ngay(2015, 2, 3).and_then(|v| v.ngay()));
    assert_eq!(r.lay("J").and_then(V::chu), Some("1960"));
    assert!(matches!(r.lay("AA"), Some(V::Thuc(x)) if (x - 12.5).abs() < 1e-9));
    assert!(matches!(r.lay("_yellow"), Some(V::Ds(v)) if v.iter().any(|c| c.chu() == Some("I"))));

    let doi = vec![(
        "AB 000002#1".to_string(),
        dong(&[("_trang_thai", V::from("Đã kiểm")), ("H", V::from("Lê Mới"))]),
    )];
    let moi = vec![
        dong(&[("_ma_ho_so", V::from("AB 000002"))]),
        dong(&[("_ma_ho_so", V::from("AB 000002"))]),
    ];
    assert_eq!(ra_soat::sua(&f, None, &doi, &moi, Some(&d.join("sl"))).unwrap(), (1, 2));
    assert_eq!(std::fs::read_dir(d.join("sl")).unwrap().count(), 1);
    let ids = ra_soat::cac_id(&f).unwrap();
    assert!(ids.contains("AB 000002#tay1") && ids.contains("AB 000002#tay2"));
    let rows = ra_soat::doc(&f, false).unwrap();
    assert_eq!(rows[1].lay("_trang_thai").and_then(V::chu), Some("Đã kiểm"));
    assert_eq!(rows[3].lay("_trang_thai").and_then(V::chu), Some("Đã kiểm"));

    let thieu = vec![("khong".to_string(), Tu::default())];
    assert!(matches!(ra_soat::sua(&f, None, &thieu, &[], None), Err(Loi::Py(e)) if e.ten() == "KeyError"));
    let cu = ra_soat::xoa_dong(&f, None, "AB 000001#1", None).unwrap();
    assert!(cu.iter().any(|(t, _)| t == "ID dòng"));
    assert_eq!(ra_soat::doc(&f, false).unwrap().len(), 4);

    let n = ra_soat::Noi {
        rows: &[mau(1), mau(2)],
        bo_qua: &[],
        ho_so: &[],
        cho_loai_bo: &[],
        ghi_chu_loai_bo: "",
        sao_luu: None,
        lan_thu: 5,
        dong_cu: &[],
    };
    assert_eq!(ra_soat::noi(&f, None, &n).unwrap(), (1, 0, vec![]));
    assert_eq!(ra_soat::noi(&f, None, &n).unwrap(), (0, 0, vec![]));
    let _ = std::fs::remove_dir_all(&d);
}

#[test]
fn bang_hong() {
    let d = thu_muc("hong");
    let f = d.join("x.xlsx");
    std::fs::write(&f, b"khong phai xlsx").unwrap();
    match ra_soat::doc(&f, false) {
        Err(Loi::Py(e)) => assert!(e.to_string().contains("(BadZipFile: File is not a zip file)")),
        _ => panic!("phải báo bảng hỏng"),
    }
    assert!(matches!(ra_soat::doc(&d.join("x.tmp"), false), Err(Loi::KhongChac(_))));
    let _ = std::fs::remove_dir_all(&d);
}

fn nk(luc: &str, ma: &str, moi: &str) -> Tu {
    let mut t = Tu::default();
    for c in quy_chu::COT {
        t.dat(c, "");
    }
    t.dat("Thời điểm", luc);
    t.dat("Mã tờ-thửa", ma);
    t.dat("Cột", "Tên chủ");
    t.dat("Sheet", "TỔNG HỢP");
    t.dat("Mới", moi);
    t
}

#[test]
fn nhat_ky_moi_nhat_theo_thoi_diem() {
    let d = thu_muc("nk");
    let f = d.join("nhat_ky_quy_chu.xlsx");
    let ds = [
        nk("2026-11-20 10:00:00", "1-1", "B"),
        nk("2026-11-19 10:00:00", "1-1", "A"),
        nk("", "1-1", "C"),
        nk("2026-11-18", "2-2", "=> x"),
    ];
    quy_chu::ghi_nhat_ky(&f, None, &ds[..2], "2026-11-23 00:00:00", "MAY").unwrap();
    quy_chu::ghi_nhat_ky(&f, None, &ds[2..], "2026-11-23 00:00:00", "MAY").unwrap();
    let doc = quy_chu::doc_nhat_ky(&f).unwrap();
    assert_eq!(doc.len(), 4);
    assert_eq!(doc[2].lay("Thời điểm").and_then(V::chu), Some("2026-11-23 00:00:00"));
    let m = quy_chu::moi_nhat(&ds, None).unwrap();
    // "" đi theo dòng ngay trước (19/11) → B (20/11) mới nhất
    assert_eq!((m[1].0.as_str(), m[1].1.lay("Tên chủ").and_then(V::chu)), ("1-1", Some("B")));
    assert_eq!(m[0].1.lay("Tên chủ").and_then(V::chu), Some("=> x"));
    assert!(quy_chu::moi_nhat(&[nk("2026-W01-1", "1", "x")], None).is_err());
    let _ = std::fs::remove_dir_all(&d);
}
