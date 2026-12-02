//! Chép từ tests/test_phieu_ke_thua.py (phần đọc): khung chữ RapidOCR giả, model OCR giả.
#![allow(clippy::type_complexity)]

use super::*;

fn d3(d: &Dong) -> (Option<i64>, &str, &str, Vec<&str>) {
    (d.stt, d.to.as_str(), d.thua.as_str(), d.nghi.clone())
}

fn dg(trang: usize, stt: i64, to: &str, thua: &str, nghi: &[&'static str]) -> Dong {
    Dong {
        trang,
        stt: Some(stt),
        to: to.into(),
        thua: thua.into(),
        nghi: nghi.to_vec(),
    }
}

#[test]
fn doc_json_dung_dang() {
    let chu = "```json\n[{\"stt\": 1, \"to\": \"12\", \"thua\": \" 34 \", \"khong_chac\": []}, {\"stt\": \"2\", \"to\": \"5\", \"thua\": \"1?\", \
               \"khong_chac\": [\"to\"]}, {\"stt\": 3, \"to\": \"\", \"thua\": \"\"}, {\"stt\": 4, \"to\": 7, \"thua\": \"8a\"}]\n```";
    assert_eq!(
        doc_json(chu, 2),
        Some(vec![
            dg(2, 1, "12", "34", &[]),
            dg(2, 2, "5", "1?", &["thua", "to"]),
            dg(2, 4, "7", "8a", &[])
        ])
    );
    assert_eq!(doc_json("[]", 1), Some(vec![]));
}

#[test]
fn doc_json_sai_dang() {
    for chu in [
        "Không đọc được ảnh.",
        "[{\"stt\": 1, \"to\": \"1\"",
        "{\"to\": \"1\"}",
        "[1, 2]",
        "[{\"to\": [\"1\"], \"thua\": \"2\"}]",
    ] {
        assert_eq!(doc_json(chu, 1), None, "{chu}");
    }
}

#[test]
fn doc_json_so_la() {
    let ca: [(&str, &str, (&str, &str, Vec<&str>)); 6] = [
        ("\"-5\"", "\"7\"", ("5", "7", vec!["to"])),
        ("\"12;13\"", "\"4\"", ("12;13", "4", vec!["to"])),
        ("\"12.\"", "4", ("12", "4", vec![])),
        ("\"3\"", "12.0", ("3", "12", vec![])),
        ("\"3\"", "1e+20", ("3", "100000000000000000000", vec!["thua"])),
        ("\"ba\"", "\"|8\"", ("ba", "8", vec!["thua", "to"])),
    ];
    for (to, thua, mong) in ca {
        let d = doc_json(&format!("[{{\"stt\": 1, \"to\": {to}, \"thua\": {thua}}}]"), 1).expect("đúng dạng");
        assert_eq!((d[0].to.as_str(), d[0].thua.as_str(), d[0].nghi.clone()), mong, "{to} {thua}");
    }
}

#[test]
fn doc_json_mot_dong() {
    let ca: [(&str, Option<(&str, &str, Vec<&str>)>); 6] = [
        (
            "{\"to\": \"12\", \"thua\": \"3a\", \"khong_chac\": [\"thua\"]}",
            Some(("12", "3a", vec!["thua"])),
        ),
        ("{\"to\": 7, \"thua\": 8.0}", Some(("7", "8", vec![]))),
        ("{\"to\": \"\", \"thua\": \"\"}", None),
        ("[{\"to\": \"1\"}]", Some(("1", "", vec!["thua"]))),
        ("không đọc được", None),
        ("{\"to\": [\"1\"], \"thua\": \"2\"}", None),
    ];
    for (chu, mong) in ca {
        let d = doc_json_dong(chu, 2, 5);
        assert_eq!(d.as_ref().map(|d| (d.to.as_str(), d.thua.as_str(), d.nghi.clone())), mong, "{chu}");
        assert!(d.is_none_or(|d| (d.trang, d.stt) == (2, Some(5))));
    }
}

fn k(t: &str, x0: f64, y0: f64, x1: f64, y1: f64, d: f64) -> Khung {
    (t.to_string(), x0, y0, x1, y1, d)
}

/// Khung chữ như RapidOCR trả cho một trang phiếu: tiêu đề cột, STT in sẵn, vài ô viết tay.
fn khung_phieu() -> Vec<Khung> {
    let mut v = vec![
        k("PHIẾU KÊ THỬA ĐẤT", 0.3, 0.02, 0.7, 0.05, 0.99),
        k("STT", 0.09, 0.2, 0.13, 0.22, 0.99),
        k("Tờ", 0.21, 0.2, 0.24, 0.22, 0.98),
        k("Thửa", 0.36, 0.2, 0.41, 0.22, 0.99),
        k("Diện tích (m²)", 0.5, 0.2, 0.62, 0.22, 0.95),
        k("Xứ đồng", 0.75, 0.2, 0.83, 0.22, 0.97),
    ];
    for i in 1..6 {
        let y = 0.25 + f64::from(i - 1) * 0.05;
        v.push(k(&i.to_string(), 0.1, y, 0.12, y + 0.02, 0.99));
    }
    v.extend([
        k("12", 0.2, 0.25, 0.24, 0.27, 0.97),
        k("345", 0.35, 0.25, 0.4, 0.27, 0.96),
        k("250", 0.52, 0.25, 0.56, 0.27, 0.9),
        k("Đồng Cửa", 0.74, 0.25, 0.85, 0.27, 0.9),
        k("3", 0.21, 0.30, 0.23, 0.32, 0.6),
        k("1", 0.36, 0.30, 0.37, 0.32, 0.95),
        k("2", 0.375, 0.30, 0.39, 0.32, 0.93),
        k("7", 0.37, 0.40, 0.39, 0.42, 0.95),
    ]);
    v
}

/// khung_phieu bỏ các ô không chắc (dòng 2, dòng 4) rồi ghi lại dòng 2 bằng ô chắc.
fn khung_chac() -> Vec<Khung> {
    let mut v: Vec<Khung> = khung_phieu()
        .into_iter()
        .filter(|x| !([0.30, 0.40].contains(&x.2) && 0.2 < x.1 && x.1 < 0.42))
        .collect();
    v.extend([k("8", 0.21, 0.30, 0.23, 0.32, 0.95), k("56", 0.35, 0.30, 0.4, 0.32, 0.97)]);
    v
}

#[test]
fn dong_tu_khung() {
    let (d, _) = doc_khung(&khung_phieu(), 3);
    assert_eq!(
        d,
        vec![dg(3, 1, "12", "345", &[]), dg(3, 2, "3", "12", &["to"]), dg(3, 4, "", "7", &["to"])]
    );
    let bo: Vec<Khung> = khung_phieu().into_iter().filter(|x| x.0 != "Tờ" && x.0 != "Thửa").collect();
    assert_eq!(doc_khung(&bo, 1), (vec![], None));
}

#[test]
fn dong_tu_khung_tieu_de_mat_dau() {
    let doi = |t: &str| match t {
        "Tờ" => "Tò".to_string(),
        "Thửa" => "Thra".to_string(),
        _ => t.to_string(),
    };
    let mut v: Vec<Khung> = khung_phieu().into_iter().map(|x| (doi(&x.0), x.1, x.2, x.3, x.4, x.5)).collect();
    v.push(k("tha", 0.6, 0.02, 0.62, 0.05, 0.9));
    let ba = |v: &[Khung]| {
        doc_khung(v, 1)
            .0
            .iter()
            .map(|d| (d.stt, d.to.clone(), d.thua.clone()))
            .collect::<Vec<_>>()
    };
    let mong: Vec<(Option<i64>, String, String)> = vec![
        (Some(1), "12".into(), "345".into()),
        (Some(2), "3".into(), "12".into()),
        (Some(4), String::new(), "7".into()),
    ];
    assert_eq!(ba(&v), mong);
    // thiếu "Thửa": tâm cột suy từ STT và Tờ theo bề rộng cột đã in
    let thieu: Vec<Khung> = v.into_iter().filter(|x| x.0 != "Thra").collect();
    assert_eq!(ba(&thieu), mong);
}

#[test]
fn chu_lech_giua_hai_dong_thi_khong_chac() {
    let mut v = khung_chac();
    v.extend([k("9", 0.37, 0.483, 0.39, 0.503, 0.99), k("5", 0.21, 0.55, 0.23, 0.57, 0.99)]);
    let (d, h) = doc_khung(&v, 1);
    let ba: Vec<_> = d.iter().map(|d| (d.stt, d.thua.clone(), d.nghi.clone())).collect();
    assert_eq!(
        ba,
        vec![
            (Some(1), "345".into(), vec![]),
            (Some(2), "56".into(), vec![]),
            (Some(5), "9".into(), vec!["thua", "to"])
        ]
    );
    let h = h.expect("hình");
    assert!((h.cao - 0.05).abs() < 1e-9 && (h.y[&5] - 0.46).abs() < 1e-9 && h.trai < 0.21 && 0.39 < h.phai);
}

// ---------------------------------------------------------------- đọc cả phiếu với máy giả
type Rap = Option<Box<dyn FnMut() -> Result<Vec<Khung>, String>>>;

struct Gia {
    rap: Rap,
    tra: Option<String>,
    loi: bool,
    lan: Vec<(String, (usize, usize))>,
}

impl Gia {
    fn moi(rap: Rap) -> Self {
        Self {
            rap,
            tra: None,
            loi: false,
            lan: Vec::new(),
        }
    }
}

impl May for Gia {
    fn co_rap(&self) -> bool {
        self.rap.is_some()
    }

    fn co_llm(&self) -> bool {
        self.tra.is_some() || self.loi
    }

    fn rap(&mut self, _img: &M8) -> Result<Vec<Khung>, String> {
        self.rap.as_mut().map_or_else(|| Err("không có".into()), |f| f())
    }

    fn llm(&mut self, img: &M8, prompt: &str) -> (Option<String>, bool) {
        self.lan.push((prompt.to_string(), (img.w, img.h)));
        if self.loi {
            (None, false)
        } else {
            (self.tra.clone(), self.tra.is_some())
        }
    }
}

fn trang(w: usize, h: usize) -> M8 {
    M8 {
        w,
        h,
        c: 3,
        d: vec![255; w * h * 3],
    }
}

fn rap(f: fn() -> Vec<Khung>) -> Rap {
    Some(Box::new(move || Ok(f())))
}

#[test]
fn rapidocr_chac_thi_khong_goi_model() {
    let mut g = Gia::moi(rap(khung_chac));
    g.tra = Some("x".into());
    let kq = doc_anh(&[trang(400, 300), trang(300, 400)], &mut g, Tran::default()).expect("đọc");
    assert!(kq.nguon == "rapidocr" && kq.canh_bao.is_empty() && g.lan.is_empty() && kq.so_trang == 2);
    let ra: Vec<_> = kq.dong.iter().map(|d| (d.trang, d3(d))).collect();
    let mong: Vec<_> = [1, 2]
        .into_iter()
        .flat_map(|t| [(t, (Some(1), "12", "345", vec![])), (t, (Some(2), "8", "56", vec![]))])
        .collect();
    assert_eq!(ra, mong);
}

#[test]
fn dong_khong_chac_gui_anh_cat_dong() {
    let mut g = Gia::moi(rap(khung_phieu));
    g.tra = Some("```json\n{\"to\": \"8\", \"thua\": \"12\", \"khong_chac\": []}\n```".into());
    let kq = doc_anh(&[trang(1000, 1400)], &mut g, Tran::default()).expect("đọc");
    assert!(kq.nguon == "ca_hai" && kq.canh_bao.is_empty());
    assert_eq!(
        kq.dong.iter().map(d3).collect::<Vec<_>>(),
        vec![
            (Some(1), "12", "345", vec![]),
            (Some(2), "8", "12", vec![]),
            (Some(4), "8", "12", vec![])
        ]
    );
    assert_eq!(g.lan.len(), 2); // dòng 2 (điểm thấp), dòng 4 (ô Tờ trống)
    assert!(g.lan.iter().all(|x| x.0 == PROMPT_DONG));
    let (w, h) = g.lan[0].1;
    assert!(w < 800 && h < 280, "{w}x{h}"); // chỉ hai ô Tờ + Thửa của dòng, không cả trang
}

#[test]
fn model_tra_sai_dang_giu_rapidocr() {
    let mut g = Gia::moi(rap(khung_phieu));
    g.tra = Some("Tôi không đọc được.".into());
    let kq = doc_anh(&[trang(400, 300)], &mut g, Tran::default()).expect("đọc");
    assert!(kq.nguon == "rapidocr" && g.lan.len() == 2);
    assert_eq!(
        kq.dong.iter().map(d3).collect::<Vec<_>>(),
        vec![
            (Some(1), "12", "345", vec![]),
            (Some(2), "3", "12", vec!["to"]),
            (Some(4), "", "7", vec!["to"])
        ]
    );
    assert!(kq.canh_bao.len() == 1 && kq.canh_bao[0].contains("RapidOCR"));
}

#[test]
fn nhieu_dong_khong_chac_gui_ca_trang_mot_lan() {
    let mut g = Gia::moi(rap(khung_phieu));
    g.tra = Some(
        r#"[{"stt": 1, "to": "99", "thua": "99"}, {"stt": 2, "to": "8", "thua": "12", "khong_chac": ["thua"]}, {"stt": 3, "to": "5", "thua": "6"}]"#
            .into(),
    );
    let kq = doc_anh(
        &[trang(400, 300)],
        &mut g,
        Tran {
            dong_cat: 1,
            ..Tran::default()
        },
    )
    .expect("đọc");
    assert!(g.lan.len() == 1 && g.lan[0].0 == PROMPT);
    // dòng 1 RapidOCR chắc: giữ; dòng 2 lấy của model; dòng 3 chỉ model thấy; dòng 4 model không đọc: giữ RapidOCR, vẫn tô
    assert_eq!(
        kq.dong.iter().map(d3).collect::<Vec<_>>(),
        vec![
            (Some(1), "12", "345", vec![]),
            (Some(2), "8", "12", vec!["thua"]),
            (Some(3), "5", "6", vec![]),
            (Some(4), "", "7", vec!["to"])
        ]
    );
    assert_eq!(kq.nguon, "ca_hai");
}

#[test]
fn khong_co_model_giu_rapidocr() {
    let mut g = Gia::moi(rap(khung_phieu));
    let kq = doc_anh(&[trang(400, 300)], &mut g, Tran::default()).expect("đọc");
    assert_eq!(kq.nguon, "rapidocr");
    assert_eq!(
        kq.dong.iter().map(|d| d.nghi.clone()).collect::<Vec<_>>(),
        vec![vec![], vec!["to"], vec!["to"]]
    );
    assert!(kq.canh_bao.len() == 1 && kq.canh_bao[0].contains("chưa nhờ được model OCR"));
}

#[test]
fn model_loi_thi_thoi_goi_ca_luot() {
    let mut g = Gia::moi(rap(khung_phieu));
    g.loi = true;
    let kq = doc_anh(&[trang(400, 300), trang(400, 300), trang(400, 300)], &mut g, Tran::default()).expect("đọc");
    assert!(kq.nguon == "rapidocr" && g.lan.len() == 1 && kq.dong.len() == 9);
}

#[test]
fn tran_so_lan_goi_model() {
    let mut g = Gia::moi(rap(khung_phieu));
    g.tra = Some("{\"to\": \"8\", \"thua\": \"12\"}".into());
    let ba = [trang(400, 300), trang(400, 300), trang(400, 300)];
    let kq = doc_anh(
        &ba,
        &mut g,
        Tran {
            lan_llm: 3,
            ..Tran::default()
        },
    )
    .expect("đọc");
    assert!(g.lan.len() == 3 && kq.dong.iter().filter(|d| !d.nghi.is_empty()).count() == 3 && !kq.canh_bao.is_empty());
}

#[test]
fn rapidocr_khong_thay_bang_thi_gui_ca_trang() {
    let mut g = Gia::moi(rap(Vec::new));
    g.tra = Some(r#"[{"stt": 1, "to": "12", "thua": "345", "khong_chac": []}]"#.into());
    let kq = doc_anh(&[trang(400, 300)], &mut g, Tran::default()).expect("đọc");
    assert!(kq.nguon == "llm" && g.lan.len() == 1);
    assert_eq!(kq.dong.iter().map(d3).collect::<Vec<_>>(), vec![(Some(1), "12", "345", vec![])]);
}

#[test]
fn khong_rapidocr_doc_bang_model() {
    let mut g = Gia::moi(None);
    g.tra = Some(r#"[{"stt": 1, "to": "12", "thua": "345"}, {"stt": 2, "to": "4", "thua": "56", "khong_chac": ["thua"]}]"#.into());
    let kq = doc_anh(&[trang(400, 300), trang(300, 400), trang(300, 400)], &mut g, Tran::default()).expect("đọc");
    assert!(kq.nguon == "llm" && kq.so_trang == 3 && kq.canh_bao.is_empty() && g.lan.len() == 3);
    let ra: Vec<_> = kq.dong.iter().map(|d| (d.trang, d.stt, d.nghi.clone())).collect();
    let mong: Vec<_> = (1..=3).flat_map(|t| [(t, Some(1), vec![]), (t, Some(2), vec!["thua"])]).collect();
    assert_eq!(ra, mong);
}

#[test]
fn model_sai_dang_ma_khong_co_rapidocr_thi_bao_loi() {
    for co_rap in [false, true] {
        let r: Rap = if co_rap {
            Some(Box::new(|| Err("hỏng".to_string())))
        } else {
            None
        };
        let mut g = Gia::moi(r);
        g.tra = Some("Tôi không đọc được.".into());
        let e = doc_anh(&[trang(400, 300)], &mut g, Tran::default()).expect_err("phải lỗi");
        assert!(
            e.cau.contains("Không đọc được phiếu") && e.trang_thai == 422 && g.lan.len() == 1,
            "{e:?}"
        );
    }
}

#[test]
fn khong_model_khong_rapidocr() {
    let e = doc_anh(&[trang(400, 300)], &mut Gia::moi(None), Tran::default()).expect_err("phải lỗi");
    assert!(e.cau.contains("chưa cài RapidOCR") && e.trang_thai == 422);
}

#[test]
fn khong_thay_dong_nao() {
    let kq = doc_anh(&[trang(400, 300)], &mut Gia::moi(rap(Vec::new)), Tran::default()).expect("đọc");
    assert!(kq.dong.is_empty() && kq.canh_bao.last().is_some_and(|c| c.starts_with("Không thấy dòng nào")));
}

fn png(w: u32, h: u32) -> Vec<u8> {
    let mut b = std::io::Cursor::new(Vec::new());
    image::RgbImage::from_pixel(w, h, image::Rgb([255, 255, 255]))
        .write_to(&mut b, image::ImageFormat::Png)
        .expect("png");
    b.into_inner()
}

#[test]
fn tep_sai() {
    let mut khong_pdf = |_: &[u8]| -> Result<Vec<M8>, LoiPhieu> { Err(LoiPhieu::moi(CAU_PDF_HONG, "anh_khong_hop_le", 415)) };
    let e = mo_tep(&[b"khong phai anh".to_vec()], &mut khong_pdf).expect_err("lỗi");
    assert_eq!((e.trang_thai, e.ma), (415, "anh_khong_hop_le"));
    let e = mo_tep(&[b"%PDF-1.4 hong".to_vec()], &mut khong_pdf).expect_err("lỗi");
    assert_eq!(e.trang_thai, 415);
    let mut muoi = |_: &[u8]| -> Result<Vec<M8>, LoiPhieu> { Ok(vec![trang(3, 4); SO_ANH_TOI_DA]) };
    assert_eq!(
        mo_tep(&[b"%PDF-".to_vec(), png(5, 5)], &mut muoi).expect_err("lỗi").ma,
        "qua_nhieu_trang"
    );
    assert_eq!(mo_tep(&[], &mut muoi).expect_err("lỗi").ma, "du_lieu_sai");
    assert_eq!(mo_tep(&[vec![b'x'; TEP_TOI_DA + 1]], &mut muoi).expect_err("lỗi").trang_thai, 413);
    assert_eq!(anh_trang_anh(b"GIF89a....").expect_err("lỗi").trang_thai, 415);
}

#[test]
fn anh_to_thu_nho() {
    let a = anh_trang_anh(&png(3000, 1000)).expect("mở");
    assert_eq!((a.w, a.h, a.c), (2500, 833, 3));
    let a = anh_trang_anh(&png(400, 300)).expect("mở");
    assert_eq!((a.w, a.h), (400, 300));
}

#[test]
fn ppm_ghi_doc_lai() {
    let tam = TamThoi::moi(None).expect("tạm");
    let p = tam.duong().join("1.ppm");
    let rgb: Vec<u8> = (0..18).collect();
    ghi_ppm(&p, 2, 3, &rgb).expect("ghi");
    let a = doc_ppm(&fs::read(&p).expect("đọc")).expect("ppm");
    assert_eq!((a.w, a.h, a.d), (2, 3, rgb));
    assert!(doc_ppm(b"P6\n2 3\n255\nxx").is_none());
}

#[test]
fn than_xong_ket_qua_va_loi() {
    let kq = KetQua {
        dong: vec![Dong {
            trang: 1,
            stt: None,
            to: "1".into(),
            thua: "2".into(),
            nghi: vec!["to"],
        }],
        nguon: "llm",
        canh_bao: vec![],
        so_trang: 1,
    };
    let mong = r#"{"lan_nhan": 2, "ket_qua": {"dong": [{"trang": 1, "stt": null, "to": "1", "thua": "2", "nghi": ["to"]}], "nguon": "llm", "canh_bao": [], "so_trang": 1}}"#;
    assert_eq!(
        than_xong(&J::Nguyen(2), Ok(kq)).str(),
        cau_hinh::json::doc(mong).expect("json").str()
    );
    let l = than_xong(&J::Nguyen(2), Err(LoiPhieu::moi(CAU_KHONG_ANH, "anh_khong_hop_le", 415)));
    assert_eq!(l.lay("loi").and_then(|x| x.lay("trang_thai")), Some(&J::Nguyen(415)));
}

#[test]
fn gon_chu_bo_dau() {
    assert_eq!(gon_chu("  Thửa  Đất "), "thua dat");
    assert_eq!(gon_chu("Tờ"), "to");
}

#[test]
fn mac_dinh_nhan_doc_phieu() {
    let a = crate::tham_so::doc(&["chay".to_string(), "--may-chu".to_string(), "http://x".to_string()]).map(|a| a.loai);
    assert!(a.is_ok_and(|l| l.iter().any(|x| x == "doc_phieu")));
}

#[test]
fn kep_vao_tran_may_chu_nhan() {
    let dai = "1".repeat(TRAN_O + 5);
    let mut dong: Vec<Dong> = (0..TRAN_DONG + 3)
        .map(|i| Dong {
            trang: 1,
            stt: Some(i as i64),
            to: "1".into(),
            thua: "2".into(),
            nghi: vec![],
        })
        .collect();
    dong[0] = Dong {
        trang: 1,
        stt: Some(-1),
        to: dai.clone(),
        thua: "2".into(),
        nghi: vec![],
    };
    dong[1].stt = Some(TRAN_STT + 1);
    let kq = KetQua {
        dong,
        nguon: "llm",
        canh_bao: vec!["x".repeat(TRAN_CAU + 9); 7],
        so_trang: 1,
    }
    .kep();
    assert_eq!(kq.dong.len(), TRAN_DONG);
    assert_eq!(
        (kq.dong[0].stt, kq.dong[0].to.chars().count(), kq.dong[0].nghi.clone()),
        (None, TRAN_O, vec!["to"])
    );
    assert_eq!(kq.dong[1].stt, None);
    assert_eq!(kq.dong[2].stt, Some(2));
    assert_eq!(kq.canh_bao.len(), TRAN_CANH_BAO);
    assert!(kq.canh_bao[0].starts_with("Phiếu đọc ra quá nhiều dòng") && kq.canh_bao.iter().all(|c| c.chars().count() <= TRAN_CAU));
}
