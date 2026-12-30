//! Luồng thử lại / chuyển nhà cung cấp với trả lời ghi sẵn (không gửi mạng). So từng ký tự với bản Python: tests/test_llm_rust.py.

use std::cell::RefCell;
use std::collections::VecDeque;

use super::*;

/// (url, Authorization, thân JSON) của một yêu cầu đã gửi
type DaGui = (String, Option<String>, Option<serde_json::Value>);

struct Gia {
    tra: RefCell<VecDeque<Result<PhanHoi, LoiGui>>>,
    da_gui: RefCell<Vec<DaGui>>,
}

impl Gia {
    fn moi(tra: Vec<Result<PhanHoi, LoiGui>>) -> Gia {
        Gia {
            tra: RefCell::new(tra.into()),
            da_gui: RefCell::new(Vec::new()),
        }
    }
}

impl Gui for Gia {
    fn gui(&self, yc: &YeuCau) -> Result<PhanHoi, LoiGui> {
        self.da_gui.borrow_mut().push((yc.url.clone(), yc.bearer.clone(), yc.than.clone()));
        self.tra.borrow_mut().pop_front().unwrap_or(Err(LoiGui::Mang("ConnectionError")))
    }
}

fn ph(ma: u16, ct: &str, than: &str) -> Result<PhanHoi, LoiGui> {
    Ok(PhanHoi {
        ma,
        loai_noi_dung: Some(ct.into()),
        than: than.as_bytes().to_vec(),
    })
}

fn ok(chu: &str) -> Result<PhanHoi, LoiGui> {
    ph(
        200,
        "application/json",
        &serde_json::json!({"choices": [{"message": {"content": chu}}]}).to_string(),
    )
}

struct AnhGia(Vec<Option<u32>>);

impl NguonAnh for AnhGia {
    type Loi = ();
    fn anh(&mut self, m: Option<u32>) -> Result<String, ()> {
        self.0.push(m);
        Ok(format!("ANH{}", m.unwrap_or(0)))
    }
}

fn nha(ten: &str, loai: Loai) -> NhaCoKhoa {
    NhaCoKhoa {
        nha: NhaCungCap {
            ten: ten.into(),
            loai,
            goc: "http://127.0.0.1:9/v1/".into(),
            bien_khoa: vec!["K".into()],
            model: "m".into(),
        },
        khoa: Some("khoa-gia".into()),
    }
}

fn chay(ds: &[NhaCoKhoa], tra: Vec<Result<PhanHoi, LoiGui>>, tc: &TuyChon) -> (KetQua, Vec<f64>, Vec<Option<u32>>, Gia) {
    let g = Gia::moi(tra);
    let mut anh = AnhGia(Vec::new());
    let mut ngu = Vec::new();
    let kq = doc_trang(ds, &mut anh, tc, &g, &mut |s| {
        ngu.push(s);
        Ok(())
    });
    let Ok(kq) = kq else { panic!("lỗi") };
    (kq, ngu, anh.0, g)
}

#[test]
fn doc_duoc_va_yeu_cau() {
    let (kq, ngu, anh, g) = chay(&[nha("c", Loai::OpenAi)], vec![ok(" chữ \n")], &TuyChon::default());
    assert_eq!(
        kq,
        KetQua::Doc {
            chu: "chữ".into(),
            nguon: "c:m".into()
        }
    );
    assert!(ngu.is_empty());
    assert_eq!(anh, vec![None]);
    let gui = g.da_gui.borrow();
    assert_eq!(gui[0].0, "http://127.0.0.1:9/v1/chat/completions");
    assert_eq!(gui[0].1.as_deref(), Some("Bearer khoa-gia"));
    let than = gui[0].2.as_ref().unwrap();
    assert_eq!(than["messages"][0]["content"][0]["text"], PROMPT);
    assert_eq!(than["messages"][0]["content"][1]["image_url"]["url"], "data:image/jpeg;base64,ANH0");
}

/// `config.LLM_CACHE_PROMPT` (PC-8 bước hai): câu lệnh thành tin system đặt đầu, tin người dùng chỉ còn ảnh — như
/// `test_nho_dem_prompt_tin_system` (tests/test_llm_so_token.py); tắt thì thân như cũ.
#[test]
fn nho_dem_cau_lenh_thanh_tin_system() {
    let tc = TuyChon {
        he_thong: true,
        prompt: Some("P".into()),
        ..TuyChon::default()
    };
    let (_, _, _, g) = chay(&[nha("c", Loai::OpenAi)], vec![ok("a")], &tc);
    let than = g.da_gui.borrow()[0].2.clone().unwrap();
    assert_eq!(
        than["messages"],
        serde_json::json!([{"role": "system", "content": "P"},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,ANH0", "detail": "high"}}]}])
    );
    let gem = yeu_cau_doc(&nha("g", Loai::Gemini), "B", "P", 5.0, true).than.unwrap();
    assert_eq!(gem["systemInstruction"], serde_json::json!({"parts": [{"text": "P"}]}));
    assert_eq!(
        gem["contents"],
        serde_json::json!([{"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": "B"}}]}])
    );
    let cu = yeu_cau_doc(&nha("g", Loai::Gemini), "B", "P", 5.0, false).than.unwrap();
    assert!(cu.get("systemInstruction").is_none());
    assert_eq!(cu["contents"][0]["parts"][0]["text"], "P");
}

#[test]
fn thu_lai_429_5xx_roi_chuyen() {
    let tra = vec![
        ph(429, "text/plain", "x"),
        ph(503, "text/plain", ""),
        ph(502, "text/plain", ""),
        ok("a"),
    ];
    let (kq, ngu, _, _) = chay(&[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi)], tra, &TuyChon::default());
    assert_eq!(
        kq,
        KetQua::Doc {
            chu: "a".into(),
            nguon: "d:m".into()
        }
    );
    assert_eq!(ngu, vec![5.0, 15.0]);
}

#[test]
fn tai_khoan_9router_khong_thu_lai() {
    let tra = vec![ph(
        503,
        "application/json",
        r#"{"error": {"message": "No active credentials for provider: codex"}}"#,
    )];
    let (kq, ngu, _, _) = chay(&[nha("c", Loai::OpenAi)], tra, &TuyChon::default());
    let KetQua::Khong { ly_do, cac_ly_do } = kq else { panic!() };
    assert!(ngu.is_empty());
    assert_eq!(cac_ly_do.len(), 1);
    assert!(
        ly_do.starts_with("c: tai_khoan_9router HTTP 503: tài khoản phía sau combo"),
        "{ly_do}"
    );
}

#[test]
fn mang_thu_lai_anh_nho_mot_lan() {
    let tc = TuyChon {
        max_side: Some(600),
        ..TuyChon::default()
    };
    let tra = vec![
        Err(LoiGui::Mang("ReadTimeout")),
        Err(LoiGui::Mang("ConnectionError")),
        Err(LoiGui::Mang("ReadTimeout")),
        ok("b"),
    ];
    let (kq, _, anh, g) = chay(&[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi)], tra, &tc);
    assert_eq!(
        kq,
        KetQua::Doc {
            chu: "b".into(),
            nguon: "d:m".into()
        }
    );
    assert_eq!(anh, vec![Some(600), Some(600)]);
    let gui = g.da_gui.borrow();
    let url_anh = |i: usize| gui[i].2.as_ref().unwrap()["messages"][0]["content"][1]["image_url"]["url"].clone();
    assert_eq!(url_anh(0), "data:image/jpeg;base64,ANH600");
    assert_eq!(url_anh(2), "data:image/jpeg;base64,ANH600");
    assert_eq!(url_anh(3), "data:image/jpeg;base64,ANH600");
}

#[test]
fn het_cach() {
    let tra = vec![
        Err(LoiGui::Mang("ReadTimeout")),
        Err(LoiGui::Mang("ReadTimeout")),
        ph(200, "application/json", "{}"),
    ];
    let (kq, _, anh, _) = chay(&[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi)], tra, &TuyChon::default());
    assert_eq!(anh, vec![None, Some(1400)]);
    assert_eq!(
        kq,
        KetQua::Khong {
            ly_do: "c: mạng ReadTimeout | c: mạng ReadTimeout (đã thử lại với ảnh nhỏ) | d: phan_hoi_la {}".into(),
            cac_ly_do: vec![
                "c: mạng ReadTimeout".into(),
                "c: mạng ReadTimeout (đã thử lại với ảnh nhỏ)".into(),
                "d: phan_hoi_la {}".into()
            ],
        }
    );
}

#[test]
fn rong_va_khong_khoa() {
    let (kq, _, _, _) = chay(&[nha("c", Loai::OpenAi)], vec![ok("  ")], &TuyChon::default());
    assert_eq!(
        kq,
        KetQua::Khong {
            ly_do: "c: phan_hoi_rong".into(),
            cac_ly_do: vec!["c: phan_hoi_rong".into()]
        }
    );
    let (kq, _, anh, _) = chay(&[], vec![], &TuyChon::default());
    assert_eq!(
        kq,
        KetQua::Khong {
            ly_do: KHONG_KHOA.into(),
            cac_ly_do: vec![]
        }
    );
    assert!(anh.is_empty());
}

#[test]
fn https_nhuong_truoc_khi_gui() {
    let mut n = nha("c", Loai::OpenAi);
    n.nha.goc = "https://api.openai.com/v1".into();
    let g = Gia::moi(vec![]);
    let kq = doc_trang(
        &[nha("a", Loai::OpenAi), n],
        &mut AnhGia(vec![]),
        &TuyChon::default(),
        &g,
        &mut |_| Ok(()),
    );
    assert!(matches!(kq, Err(LoiDoc::KhongChac(_))));
    assert!(g.da_gui.borrow().is_empty());
}

#[test]
fn gemini_va_thu_model_kiem() {
    let tra = vec![ph(
        200,
        "application/json",
        r#"{"candidates": [{"content": {"parts": [{"text": "g"}]}}]}"#,
    )];
    let (kq, _, _, g) = chay(&[nha("g", Loai::Gemini)], tra, &TuyChon::default());
    assert_eq!(
        kq,
        KetQua::Doc {
            chu: "g".into(),
            nguon: "g:m".into()
        }
    );
    assert_eq!(
        g.da_gui.borrow()[0].0,
        "http://127.0.0.1:9/v1/models/m:generateContent?key=khoa-gia"
    );

    let g = Gia::moi(vec![ph(429, "text/plain", "x"), ok("OK")]);
    let kq = thu_model(&[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi)], 30.0, &g);
    assert_eq!(kq, Ok(KetQuaThu::Dat("d".into())));
    let g = Gia::moi(vec![Err(LoiGui::Mang("ConnectionError")), ph(401, "", "")]);
    let kq = thu_model(&[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi)], 30.0, &g);
    assert_eq!(
        kq,
        Ok(KetQuaThu::Khong {
            loai: "mang",
            ly_do: "c: mạng ConnectionError".into()
        })
    );

    let g = Gia::moi(vec![ph(401, "", ""), Err(LoiGui::Mang("ConnectionError"))]);
    let kq = kiem_ket_noi(&[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi)], &nha_mac_dinh(), 3.0, &g);
    assert_eq!(
        kq,
        Ok((
            false,
            "http://127.0.0.1:9/v1/ trả HTTP 401 — khóa sai hoặc không có quyền; không kết nối được http://127.0.0.1:9/v1/".into()
        ))
    );
    assert_eq!(
        kiem_ket_noi(&[], &nha_mac_dinh(), 3.0, &g),
        Ok((false, "chưa có khóa NINE_ROUTER_API_KEY".into()))
    );
    let mut khong = nha("c", Loai::OpenAi);
    khong.khoa = None;
    let g = Gia::moi(vec![ph(200, "", "")]);
    assert!(kiem_ket_noi(&[khong], &[], 3.0, &g).is_ok_and(|(d, _)| d));
    assert_eq!(g.da_gui.borrow()[0].1.as_deref(), Some("Bearer None"));
}

#[test]
fn kiem_moi_url_khong_kiem_truoc() {
    let mut s = nha("c", Loai::OpenAi);
    s.nha.goc = "https://may.vd/v1".into();
    let g = Gia::moi(vec![ph(200, "", "")]);
    assert!(kiem_ket_noi(std::slice::from_ref(&s), &[], 3.0, &g).is_err());
    assert!(g.da_gui.borrow().is_empty());
    assert_eq!(
        kiem_ket_noi_moi_url(&[s], &[], 3.0, &g),
        Ok((true, "c (m @ https://may.vd/v1)".into()))
    );
    assert_eq!(
        kiem_ket_noi_moi_url(&[], &nha_mac_dinh(), 3.0, &g),
        Ok((false, "chưa có khóa NINE_ROUTER_API_KEY".into()))
    );
}

#[test]
fn co_khoa_loc() {
    let ds = co_khoa(&nha_mac_dinh(), |b| (b == "NINE_ROUTER_API_KEY").then(|| "k".to_string()));
    assert_eq!(ds.len(), 1);
    assert!(co_khoa(&nha_mac_dinh(), |_| Some(String::new())).is_empty());
}

// ---- kiểm chéo: dạng bản Python làm khác (requests) → bản Rust nhường

#[test]
fn url_la_nhuong() {
    assert!(url_gui_duoc("http://127.0.0.1:20128/v1/models/bat-lin:generateContent"));
    for la in [
        "http://u:p@127.0.0.1/v1",
        "http://u@127.0.0.1/v1",
        "http://127.0.0.1/v1/%41",
        "http://127.0.0.1/v1/models/a|b",
        "http://127.0.0.1/v1/models/a^b",
        "http://127.0.0.1/v1/mô hình",
        "http://127.0.0.1/v 1",
        "http://127.0.0.1/v1\\x",
    ] {
        assert!(!url_gui_duoc(la), "{la}");
    }
}

#[test]
fn thoi_han_khong_duong_khong_gui() {
    for cho in [0.0, -1.0, f64::NAN, f64::INFINITY] {
        let yc = YeuCau {
            phuong_thuc: PhuongThuc::Get,
            url: "http://127.0.0.1:9/v1/models".into(),
            bearer: None,
            than: None,
            cho,
        };
        assert!(matches!(GuiHttp.gui(&yc), Err(LoiGui::KhongChac(_))), "{cho}");
    }
}

#[test]
fn khong_content_type_chi_nhuong_khi_can_than() {
    let khong = |ma: u16, than: &str| -> Result<PhanHoi, LoiGui> {
        Ok(PhanHoi {
            ma,
            loai_noi_dung: None,
            than: than.as_bytes().to_vec(),
        })
    };
    // 200 / 401: bản Python không dùng thân — bản Rust không cần đoán bảng mã
    let g = Gia::moi(vec![khong(401, "Đấấ"), khong(200, "Đấấ ~")]);
    let kq = thu_model(&[nha("a", Loai::OpenAi), nha("b", Loai::Gemini)], 5.0, &g);
    assert_eq!(kq, Ok(KetQuaThu::Dat("b".into())));
    // 500 không Content-Type: requests đoán (charset_normalizer) → nhường
    let g = Gia::moi(vec![khong(500, "Đấấ")]);
    assert!(thu_model(&[nha("a", Loai::OpenAi)], 5.0, &g).is_err());
    let kq = doc_trang(
        &[nha("a", Loai::OpenAi)],
        &mut AnhGia(vec![]),
        &TuyChon::default(),
        &Gia::moi(vec![khong(503, "z3hX8BM$~~")]),
        &mut |_| Ok(()),
    );
    assert!(matches!(kq, Err(LoiDoc::KhongChac(_))));
}

#[test]
fn so_lon_va_ky_tu_moi_trong_phan_hoi_la() {
    for than in [
        r#"{"candidates": {"n": 123456789012345678901234567890}}"#,
        r#"{"candidates": [], "n": -0}"#,
        "{\"candidates\": {\"k\": \"\u{897}\"}}",
    ] {
        let kq = doc_trang(
            &[nha("g", Loai::Gemini)],
            &mut AnhGia(vec![]),
            &TuyChon::default(),
            &Gia::moi(vec![ph(200, "application/json", than)]),
            &mut |_| Ok(()),
        );
        assert!(matches!(kq, Err(LoiDoc::KhongChac(_))), "{than}");
    }
    // ký tự cũ (Python cũng in được) và số trong khoảng: bản Rust tự làm
    let kq = doc_trang(
        &[nha("g", Loai::Gemini)],
        &mut AnhGia(vec![]),
        &TuyChon::default(),
        &Gia::moi(vec![ph(
            200,
            "application/json",
            r#"{"candidates": {"k": "ắ😀", "n": -9223372036854775808}}"#,
        )]),
        &mut |_| Ok(()),
    );
    let Ok(KetQua::Khong { ly_do, .. }) = kq else { panic!("{kq:?}") };
    assert_eq!(ly_do, "g: phan_hoi_la {'candidates': {'k': 'ắ😀', 'n': -9223372036854775808}}");
}

/// Số đếm từng lời gọi như `ghi_goi` của bản Python (tests/test_llm_so_token.py): đạt có usage, thiếu usage, rỗng, lỗi, mạng.
fn dem(ds: &[NhaCoKhoa], tra: Vec<Result<PhanHoi, LoiGui>>) -> (KetQua, Vec<LoiGoi>) {
    let g = Gia::moi(tra);
    let mut goi = Vec::new();
    let tc = TuyChon {
        cho_thu_lai: Vec::new(),
        ..TuyChon::default()
    };
    let kq = doc_trang_dem(ds, &mut AnhGia(Vec::new()), &tc, &g, &mut |_| Ok(()), &mut |x| goi.push(x));
    let Ok(kq) = kq else { panic!("lỗi") };
    (kq, goi)
}

fn tom(g: &LoiGoi) -> (&str, bool, bool, i64, Option<[i64; 4]>) {
    (g.model.as_str(), g.loi, g.khong_ro, g.anh, g.token)
}

#[test]
fn dem_loi_goi_nhu_ghi_goi() {
    let usage = r#""usage": {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200, "prompt_tokens_details": {"cached_tokens": 300}}"#;
    let co = |chu: &str, them: &str| {
        ph(
            200,
            "application/json",
            &format!(r#"{{"choices": [{{"message": {{"content": "{chu}"}}}}], {them}}}"#),
        )
    };
    // đạt, có usage và tên mô hình thật
    let (kq, goi) = dem(
        &[nha("c", Loai::OpenAi)],
        vec![co("chữ", &format!(r#"{usage}, "model": "mo-hinh-that""#))],
    );
    assert!(matches!(kq, KetQua::Doc { .. }));
    assert_eq!(
        goi.iter().map(tom).collect::<Vec<_>>(),
        [("mo-hinh-that", false, false, 1, Some([1000, 200, 1200, 300]))]
    );
    assert!(goi[0].giay >= 0.0);
    // thiếu usage / usage kiểu lạ / model không phải chuỗi: "không rõ", tên trong cấu hình
    let (_, goi) = dem(&[nha("c", Loai::OpenAi)], vec![ok("chữ")]);
    assert_eq!(goi.iter().map(tom).collect::<Vec<_>>(), [("m", false, true, 1, None)]);
    let (_, goi) = dem(
        &[nha("c", Loai::OpenAi)],
        vec![co("chữ", r#""usage": {"prompt_tokens": "nhiều"}, "model": 7"#)],
    );
    assert_eq!(goi.iter().map(tom).collect::<Vec<_>>(), [("m", false, true, 1, None)]);
    // trả lời rỗng nhưng có usage: một lời gọi hỏng, token vẫn tính, không ghi lần hai
    let (kq, goi) = dem(&[nha("c", Loai::OpenAi)], vec![co("", usage)]);
    assert!(matches!(kq, KetQua::Khong { .. }));
    assert_eq!(
        goi.iter().map(tom).collect::<Vec<_>>(),
        [("m", true, false, 1, Some([1000, 200, 1200, 300]))]
    );
    // HTTP lỗi, lỗi mạng (thử lại ảnh nhỏ), phản hồi lạ: mỗi yêu cầu một lời gọi hỏng, không token
    let (_, goi) = dem(
        &[nha("c", Loai::OpenAi), nha("d", Loai::OpenAi), nha("e", Loai::OpenAi)],
        vec![
            ph(429, "text/plain", "quota"),
            Err(LoiGui::Mang("ReadTimeout")),
            Err(LoiGui::Mang("ReadTimeout")),
            ph(200, "application/json", "{}"),
        ],
    );
    assert_eq!(goi.iter().map(tom).collect::<Vec<_>>(), [("m", true, false, 1, None); 4]);
    // stream SSE: usage ở mẩu cuối
    let sse = "data: {\"choices\": [{\"delta\": {\"content\": \"chữ\"}}], \"model\": \"m-sse\"}\n\ndata: {\"choices\": [], \"usage\": {\"prompt_tokens\": 11, \"completion_tokens\": 2, \"total_tokens\": 13}}\n\ndata: [DONE]\n";
    let (_, goi) = dem(&[nha("c", Loai::OpenAi)], vec![ph(200, "text/event-stream; charset=utf-8", sse)]);
    assert_eq!(
        goi.iter().map(tom).collect::<Vec<_>>(),
        [("m-sse", false, false, 1, Some([11, 2, 13, 0]))]
    );
    // Gemini: usageMetadata + modelVersion
    let gem = r#"{"candidates": [{"content": {"parts": [{"text": "a"}]}}], "modelVersion": "gem-x",
                  "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 1, "totalTokenCount": 12, "cachedContentTokenCount": 4}}"#;
    let (_, goi) = dem(&[nha("g", Loai::Gemini)], vec![ph(200, "application/json", gem)]);
    assert_eq!(
        goi.iter().map(tom).collect::<Vec<_>>(),
        [("gem-x", false, false, 1, Some([9, 1, 12, 4]))]
    );
}

/// Cổng loại ảnh (BM-10): loại trong LLM_SEND_ALLOWED qua; thiếu / lạ → câu lý do trùng bản Python (tests/test_llm_duoc_gui.py)
#[test]
fn cong_loai_anh() {
    for l in LLM_SEND_ALLOWED {
        assert_eq!(ly_do_chan(Some(l)), None);
    }
    assert_eq!(
        ly_do_chan(None).as_deref(),
        Some("chặn gửi model: lời gọi không ghi loại ảnh (loai_anh=)")
    );
    assert_eq!(ly_do_chan(Some("")), ly_do_chan(None));
    assert_eq!(
        ly_do_chan(Some("so_do")).as_deref(),
        Some("chặn gửi model: loại ảnh 'so_do' không có trong config.LLM_SEND_ALLOWED")
    );
}
