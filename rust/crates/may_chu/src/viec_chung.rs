//! Quy tắc thuê việc của hàng đợi (bảng `viec`) phía Rust — MỘT NGUỒN cho hai nơi (KT-3, 28/11/2026): tuyến ghi của cửa
//! (`tuyen_ghi/viec.rs`, `tuyen_ghi/tho.rs`: máy thợ / quản trị viên hỏi việc, gia hạn, báo lỗi xin thử lại) và máy làm việc của máy chủ
//! (`viec_nen/lam_viec.rs`: nhận, quét quá hạn, trả việc khi dừng, báo lỗi xin thử lại / báo xong rồi xóa việc của thân việc bản Rust).
//! Ở đây có câu SQL và cách đọc kết quả của NHẬN, GIA HẠN, TRẢ VỀ HÀNG,
//! QUÉT QUÁ HẠN, đúng như `trung_tam/viec.py` (bản chuẩn: nhan / gia_han / bao_loi / tra_lai / tra_qua_han / xong). Đổi quy tắc thuê thì sửa
//! `trung_tam/viec.py` rồi sửa ở đây — không viết lại các câu này ở nơi khác (test `test_quy_tac_thue_mot_noi_rust` đọc mã nguồn kiểm).
//!
//! Sự kiện `viec` của mỗi chuyển trạng thái do nơi gọi phát qua [`PhatViec`] (cửa dựng từ việc đọc lại, máy làm việc dựng ngay trong
//! CSDL), cùng thứ tự lệnh như bản Python: ghi một dòng → phát → dòng kế. Giao dịch do nơi gọi mở / chốt.

use sqlx::PgConnection;

/// viec.SO_LAN_TOI_DA
pub(crate) const SO_LAN_TOI_DA: i32 = 3;
/// viec.CHI_MAY_CHU — chỉ máy làm việc của máy chủ (không thiết bị) nhận.
const CHI_MAY_CHU: &[&str] = &["buoc_1"];
/// viec.LOAI_ANH — việc ảnh / PDF / OCR cho máy thợ: `tham_so.tep` (sha256) ghi vào viec_tep lúc giao (GĐ A, 01/12/2026).
pub(crate) const LOAI_ANH: &[&str] = &["anh_trang", "doc_bia", "anh_ra_soat", "doc_phieu", "anh_don"];
/// may_tho.DON_TEP_GOI: thay danh sách tệp của việc $1, dọn danh sách của việc đã thôi `dang_lam` (khóa theo thứ tự cố định, bỏ dòng đang
/// bị lượt khác giữ).
pub(crate) const DON_TEP_GOI: &str = "DELETE FROM viec_tep WHERE ctid = ANY (ARRAY(
    SELECT ctid FROM viec_tep
     WHERE viec_id = $1 OR viec_id IN (SELECT id FROM viec WHERE trang_thai <> 'dang_lam')
     ORDER BY viec_id, sha256 FOR UPDATE SKIP LOCKED))";
/// may_tho.ghi_tep_goi: thêm theo thứ tự sha256, trùng thì thôi.
pub(crate) const THEM_TEP_GOI: &str = "INSERT INTO viec_tep (viec_id, sha256) SELECT $1, unnest($2::text[]) ON CONFLICT DO NOTHING";
/// viec.TRA_SAU_GIAY
pub(crate) const TRA_SAU_GIAY: i64 = 1800;
/// viec.CAU_VE_HANG / CAU_DUNG
const CAU_VE_HANG: &str = "Máy đang làm việc này mất liên lạc quá lâu — việc đã về hàng đợi, sẽ làm lại từ đầu.";
const CAU_DUNG: &str = "Máy làm việc dừng giữa chừng (khởi động lại dịch vụ) — việc đã về hàng đợi, sẽ làm lại từ đầu.";

/// Lọc của viec.nhan: đúng loại; việc nhắm một máy thợ (`tham_so.may_tho` = id thiết bị) / máy thợ của một người (`tham_so.may_tho_cua`
/// = id người) chỉ máy đó / người đó nhận — $2 / $3 NULL (máy làm việc của máy chủ) thì chỉ việc không nhắm ai, như `nham IS NULL` của
/// bản Python; có địa bàn thì thêm `dia_ban_id = $4`.
macro_rules! loc_nhan {
    ($dia_ban:literal) => {
        concat!(
            "loai = ANY($1) AND (tham_so ->> 'may_tho' IS NULL OR tham_so ->> 'may_tho' = $2) ",
            "AND (tham_so ->> 'may_tho_cua' IS NULL OR tham_so ->> 'may_tho_cua' = $3)",
            $dia_ban
        )
    };
}

macro_rules! hai_cau {
    ($dau:literal, $cuoi:literal) => {
        [
            concat!($dau, loc_nhan!(""), $cuoi),
            concat!($dau, loc_nhan!(" AND dia_ban_id = $4"), $cuoi),
        ]
    };
}

/// Việc quá hạn thuê đã nhận đủ SO_LAN_TOI_DA lần (thứ tự như câu của bản Python: không ORDER BY). Số 3 = SO_LAN_TOI_DA (test kiểm).
const HONG_HAN: [&str; 2] = hai_cau!(
    "SELECT id, so_lan_nhan FROM viec WHERE ",
    " AND trang_thai = 'dang_lam' AND han_thue < now() AND so_lan_nhan >= 3 FOR UPDATE SKIP LOCKED"
);
/// Việc cũ nhất đang chờ (đã tới giờ hẹn) hoặc đang làm mà quá hạn thuê.
const CHO_NHAN: [&str; 2] = hai_cau!(
    "SELECT id FROM viec WHERE ",
    " AND ((trang_thai = 'cho' AND (khong_truoc IS NULL OR khong_truoc <= now())) OR (trang_thai = 'dang_lam' AND han_thue < now()))
     ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
);
/// Giao việc cho thiết bị $2 (NULL = máy làm việc của máy chủ), thuê $3 giây. nhat_ky_truc_tiep = None qua ORM: JSON null khi đang có
/// giá trị, trống thì để trống.
const GIAO: &str = "UPDATE viec SET trang_thai = 'dang_lam', thiet_bi_nhan_id = $2, so_lan_nhan = so_lan_nhan + 1,
        han_thue = now() + make_interval(secs => $3::float8), bat_dau_luc = now(), tien_do = 0, thong_bao = '',
        nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END
  WHERE id = $1 RETURNING so_lan_nhan, loai";
/// viec._ngung
const NGUNG: &str = "UPDATE viec SET trang_thai = 'loi', xong_luc = now(), han_thue = NULL, loi = $2 WHERE id = $1";
/// viec.gia_han: lùi hạn thuê, tiến độ / câu tiến độ khi có.
const LUI_HAN: &str = "UPDATE viec SET han_thue = now() + make_interval(secs => $2::float8), tien_do = coalesce($3, tien_do),
                 thong_bao = coalesce($4, thong_bao)
  WHERE id = $1";

/// Về hàng đợi: bỏ máy nhận, hạn thuê; câu cho người xem.
macro_rules! ve_hang {
    () => {
        "UPDATE viec SET trang_thai = 'cho', thiet_bi_nhan_id = NULL, han_thue = NULL, thong_bao = $2 WHERE id = $1"
    };
}
/// viec.tra_lai(phiên, None, …): chỉ khi máy làm việc của máy chủ còn giữ đúng lần nhận $3 (= viec._dang_giu).
const TRA_LAI: &str = concat!(
    ve_hang!(),
    " AND trang_thai = 'dang_lam' AND thiet_bi_nhan_id IS NULL AND so_lan_nhan = $3 RETURNING id"
);

/// Việc sau viec.xong (đọc lại trong cùng giao dịch): tham_so lúc xong (cờ `lai` có thể vừa được đặt trong lúc chạy), người xếp và
/// khoa_trung để thân việc xếp lượt kế như so_nen.lam.
pub(crate) struct ViecSauXong {
    pub tham_so: serde_json::Value,
    pub nguoi_tao_id: Option<i64>,
    pub khoa_trung: Option<String>,
}

/// viec.xong(phiên, None, id, lần nhận, ket_qua): xong kèm kết quả, KHÔNG xóa việc (trang Rà soát đọc việc gần nhất). Không còn giữ
/// việc → None, không ghi gì.
pub(crate) async fn xong_ket_qua<P: PhatViec>(p: &mut P, id: i64, lan_nhan: i32, ket_qua: &str) -> Result<Option<ViecSauXong>, P::Loi> {
    if dang_giu(p, id, lan_nhan).await?.is_none() {
        return Ok(None);
    }
    sqlx::query(
        "UPDATE viec SET trang_thai = 'xong', ket_qua = $2::jsonb, tien_do = 100, xong_luc = now(), han_thue = NULL,
            nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END
          WHERE id = $1",
    )
    .bind(id)
    .bind(ket_qua)
    .execute(p.kn())
    .await?;
    p.phat(id).await?;
    let (tham_so, nguoi_tao_id, khoa_trung): (serde_json::Value, Option<i64>, Option<String>) =
        sqlx::query_as("SELECT tham_so, nguoi_tao_id, khoa_trung FROM viec WHERE id = $1")
            .bind(id)
            .fetch_one(p.kn())
            .await?;
    Ok(Some(ViecSauXong {
        tham_so,
        nguoi_tao_id,
        khoa_trung,
    }))
}

/// viec.bao_loi(phiên, None, id, lần nhận, câu, thu_lai=False, ket_qua): kết thúc ở `loi`; ket_qua chỉ ghi khi truyền (log rỗng thì
/// giữ ket_qua cũ như bản Python). Không còn giữ việc → false, không ghi gì.
pub(crate) async fn bao_loi_ket_thuc<P: PhatViec>(
    p: &mut P,
    id: i64,
    lan_nhan: i32,
    cau: &str,
    ket_qua: Option<&str>,
) -> Result<bool, P::Loi> {
    if dang_giu(p, id, lan_nhan).await?.is_none() {
        return Ok(false);
    }
    sqlx::query(
        "UPDATE viec SET trang_thai = 'loi', loi = $2, xong_luc = now(), han_thue = NULL,
            ket_qua = CASE WHEN $3::text IS NULL THEN ket_qua ELSE $3::jsonb END
          WHERE id = $1",
    )
    .bind(id)
    .bind(cau)
    .bind(ket_qua)
    .execute(p.kn())
    .await?;
    p.phat(id).await?;
    Ok(true)
}

/// viec.tao(phiên, người, địa bàn, loại, tham_so, phiên OCR, khoa_trung, khong_truoc=now()+giây): xếp việc trong SAVEPOINT rồi phát
/// sự kiện `them` → id việc mới. Đã có việc cùng khoa_trung đang mở ở địa bàn → Ok(Err(())) (LoiApi da_co của bản Python); lỗi khác
/// (khóa ngoại sai…) nổi lên như bản Python.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn tao<P: PhatViec>(
    p: &mut P,
    nguoi_tao_id: Option<i64>,
    dia_ban_id: i64,
    loai: &str,
    tham_so: &str,
    phien_ocr_id: Option<i64>,
    khoa_trung: Option<&str>,
    khong_truoc_giay: Option<i64>,
) -> Result<Result<i64, ()>, P::Loi> {
    let khoa_trung = khoa_trung.filter(|k| !k.is_empty());
    sqlx::query("SAVEPOINT tao_viec_chung").execute(p.kn()).await?;
    let them: Result<i64, sqlx::Error> = sqlx::query_scalar(
        "INSERT INTO viec (dia_ban_id, phien_ocr_id, loai, khoa_trung, tham_so, nguoi_tao_id, khong_truoc)
         VALUES ($1, $2, $3, $4, $5::jsonb, $6,
                 CASE WHEN $7::bigint IS NULL THEN NULL ELSE now() + make_interval(secs => $7::float8) END)
         RETURNING id",
    )
    .bind(dia_ban_id)
    .bind(phien_ocr_id)
    .bind(loai)
    .bind(khoa_trung)
    .bind(tham_so)
    .bind(nguoi_tao_id)
    .bind(khong_truoc_giay)
    .fetch_one(p.kn())
    .await;
    match them {
        Ok(id) => {
            sqlx::query("RELEASE SAVEPOINT tao_viec_chung").execute(p.kn()).await?;
            p.phat_them(id).await?;
            Ok(Ok(id))
        }
        Err(e) => {
            sqlx::query("ROLLBACK TO SAVEPOINT tao_viec_chung").execute(p.kn()).await?;
            sqlx::query("RELEASE SAVEPOINT tao_viec_chung").execute(p.kn()).await?;
            if let Some(khoa) = khoa_trung {
                let da_co: bool = sqlx::query_scalar(
                    "SELECT EXISTS (SELECT 1 FROM viec WHERE dia_ban_id = $1 AND khoa_trung = $2
                                      AND trang_thai IN ('cho', 'dang_lam'))",
                )
                .bind(dia_ban_id)
                .bind(khoa)
                .fetch_one(p.kn())
                .await?;
                if da_co {
                    return Ok(Err(()));
                }
            }
            Err(e.into())
        }
    }
}

/// viec.tra_qua_han: đang làm, quá hạn thuê hơn $1 giây, theo id, dòng đang bị khóa thì bỏ qua.
const QUA_HAN_LAU: &str =
    "SELECT id, so_lan_nhan FROM viec WHERE trang_thai = 'dang_lam' AND han_thue < now() - make_interval(secs => $1::float8)
  ORDER BY id FOR UPDATE SKIP LOCKED";

/// Nơi gọi: kết nối (đang trong giao dịch của nơi gọi) + cách phát sự kiện `viec` 'sua' của việc vừa ghi (viec._phat).
pub(crate) trait PhatViec {
    type Ra;
    type Loi: From<sqlx::Error>;
    fn kn(&mut self) -> &mut PgConnection;
    async fn phat(&mut self, id: i64) -> Result<Self::Ra, Self::Loi>;
    /// viec._phat(..., 'them') cho việc vừa xếp (viec.tao).
    async fn phat_them(&mut self, id: i64) -> Result<Self::Ra, Self::Loi> {
        self.phat(id).await
    }
}

/// Ai hỏi việc (tham số của viec.nhan).
pub(crate) struct Hoi<'a> {
    pub loai: &'a [String],
    /// None = máy làm việc của máy chủ.
    pub thiet_bi: Option<i64>,
    pub nguoi: Option<i64>,
    pub dia_ban: Option<i64>,
}

/// Việc vừa nhận.
pub struct DaNhan {
    pub id: i64,
    pub lan_nhan: i32,
    pub loai: String,
}

fn cau_ngung(so_lan: i32) -> String {
    format!("Máy làm việc này đã ngừng giữa chừng {so_lan} lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại việc nếu vẫn cần.")
}

/// viec._ngung: việc quá hạn đã nhận đủ SO_LAN_TOI_DA lần → `loi`.
async fn ngung<P: PhatViec>(p: &mut P, id: i64, so_lan: i32) -> Result<(), P::Loi> {
    sqlx::query(NGUNG).bind(id).bind(cau_ngung(so_lan)).execute(p.kn()).await?;
    p.phat(id).await?;
    Ok(())
}

/// viec.nhan: việc quá hạn đủ lượt → `loi`; rồi giao việc cũ nhất đủ điều kiện, thuê `giay_thue` giây → việc đã giao + thứ nơi gọi
/// phát (việc đọc lại), hoặc None khi không có gì để làm.
pub(crate) async fn nhan<P: PhatViec>(p: &mut P, hoi: &Hoi<'_>, giay_thue: i64) -> Result<Option<(DaNhan, P::Ra)>, P::Loi> {
    let loai: Vec<&str> = hoi
        .loai
        .iter()
        .map(String::as_str)
        .filter(|x| hoi.thiet_bi.is_none() || !CHI_MAY_CHU.contains(x))
        .collect();
    let i = usize::from(hoi.dia_ban.is_some());
    let (tb, nd) = (hoi.thiet_bi.map(|x| x.to_string()), hoi.nguoi.map(|x| x.to_string()));
    let mut cau = sqlx::query_as::<_, (i64, i32)>(HONG_HAN[i]).bind(&loai).bind(&tb).bind(&nd);
    if let Some(d) = hoi.dia_ban {
        cau = cau.bind(d); // câu lọc địa bàn chỉ có ở bản thứ hai, như bản Python thêm điều kiện khi có dia_ban_id
    }
    let hong = cau.fetch_all(p.kn()).await?;
    for (id, so_lan) in hong {
        ngung(p, id, so_lan).await?;
    }
    let mut cau = sqlx::query_scalar::<_, i64>(CHO_NHAN[i]).bind(&loai).bind(&tb).bind(&nd);
    if let Some(d) = hoi.dia_ban {
        cau = cau.bind(d);
    }
    let Some(id) = cau.fetch_optional(p.kn()).await? else {
        return Ok(None);
    };
    let (lan_nhan, loai): (i32, String) = sqlx::query_as(GIAO)
        .bind(id)
        .bind(hoi.thiet_bi)
        .bind(giay_thue)
        .fetch_one(p.kn())
        .await?;
    if LOAI_ANH.contains(&loai.as_str()) {
        let tep = tep_viec_anh(p, id).await?;
        if !tep.is_empty() {
            sqlx::query(DON_TEP_GOI).bind(id).execute(p.kn()).await?;
            sqlx::query(THEM_TEP_GOI).bind(id).bind(&tep).execute(p.kn()).await?;
        }
    }
    let ra = p.phat(id).await?;
    Ok(Some((DaNhan { id, lan_nhan, loai }, ra)))
}

/// viec.tep_viec_anh: `tham_so.tep` → sha256 (bỏ lặp, xếp tăng như `sorted(set(…))` của may_tho.ghi_tep_goi); không phải danh sách
/// sha256 thường (64 hex chữ thường) → rỗng.
async fn tep_viec_anh<P: PhatViec>(p: &mut P, id: i64) -> Result<Vec<String>, P::Loi> {
    let chu: Option<String> = sqlx::query_scalar("SELECT (tham_so -> 'tep')::text FROM viec WHERE id = $1")
        .bind(id)
        .fetch_one(p.kn())
        .await?;
    let ds: Vec<serde_json::Value> = match chu.as_deref().map(serde_json::from_str::<serde_json::Value>) {
        Some(Ok(serde_json::Value::Array(d))) => d,
        _ => return Ok(Vec::new()),
    };
    let la_sha = |s: &str| s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'));
    let mut tep: Vec<String> = Vec::with_capacity(ds.len());
    for x in &ds {
        match x.as_str() {
            Some(s) if la_sha(s) => tep.push(s.to_string()),
            _ => return Ok(Vec::new()),
        }
    }
    tep.sort_unstable();
    tep.dedup();
    Ok(tep)
}

/// viec.gia_han sau khi đã kiểm máy còn giữ việc (viec._dang_giu — nơi gọi): lùi hạn thuê, ghi tiến độ / câu tiến độ khi có.
pub(crate) async fn lui_han(
    kn: &mut PgConnection,
    id: i64,
    giay_thue: i64,
    tien_do: Option<i32>,
    thong_bao: Option<&str>,
) -> Result<(), sqlx::Error> {
    sqlx::query(LUI_HAN)
        .bind(id)
        .bind(giay_thue)
        .bind(tien_do)
        .bind(thong_bao)
        .execute(kn)
        .await?;
    Ok(())
}

/// viec.bao_loi(thu_lai=True) còn lượt, sau khi đã kiểm máy còn giữ việc: về hàng đợi kèm câu lỗi (chưa phát — nơi gọi phát).
pub(crate) async fn ve_hang(kn: &mut PgConnection, id: i64, cau: &str) -> Result<(), sqlx::Error> {
    sqlx::query(ve_hang!()).bind(id).bind(cau).execute(kn).await?;
    Ok(())
}

/// viec.tra_lai(phiên, None, id, lần nhận): máy làm việc của máy chủ còn giữ đúng lần nhận đó → về `cho` (câu CAU_DUNG), phát → true.
pub(crate) async fn tra_lai<P: PhatViec>(p: &mut P, id: i64, lan_nhan: i32) -> Result<bool, P::Loi> {
    let co: Option<i64> = sqlx::query_scalar(TRA_LAI)
        .bind(id)
        .bind(CAU_DUNG)
        .bind(lan_nhan)
        .fetch_optional(p.kn())
        .await?;
    if co.is_some() {
        p.phat(id).await?;
    }
    Ok(co.is_some())
}

/// viec._dang_giu(phiên, None, id, lần nhận) không ném: khóa dòng việc, máy làm việc của máy chủ còn giữ đúng lần nhận đó → số lần
/// nhận; không còn giữ (đã hủy / đã xong / máy khác nhận / không có việc) → None, không ghi gì (bản Python ném LoiApi `mat_viec`).
async fn dang_giu<P: PhatViec>(p: &mut P, id: i64, lan_nhan: i32) -> Result<Option<i32>, P::Loi> {
    let dong: Option<(String, Option<i64>, i32)> =
        sqlx::query_as("SELECT trang_thai, thiet_bi_nhan_id, so_lan_nhan FROM viec WHERE id = $1 FOR UPDATE")
            .bind(id)
            .fetch_optional(p.kn())
            .await?;
    Ok(match dong {
        Some((trang_thai, None, so_lan)) if trang_thai == "dang_lam" && so_lan == lan_nhan => Some(so_lan),
        _ => None,
    })
}

/// viec.bao_loi(phiên, None, id, lần nhận, câu, thu_lai=True): còn giữ việc và còn lượt → về hàng đợi kèm câu lỗi; hết lượt → `loi`
/// kèm câu đó (ket_qua giữ nguyên như khi bản Python không truyền). Không còn giữ việc → false, không ghi gì.
pub(crate) async fn bao_loi_thu_lai<P: PhatViec>(p: &mut P, id: i64, lan_nhan: i32, cau: &str) -> Result<bool, P::Loi> {
    let Some(so_lan) = dang_giu(p, id, lan_nhan).await? else {
        return Ok(false);
    };
    if so_lan < SO_LAN_TOI_DA {
        ve_hang(p.kn(), id, cau).await?;
    } else {
        sqlx::query(NGUNG).bind(id).bind(cau).execute(p.kn()).await?;
    }
    p.phat(id).await?;
    Ok(true)
}

/// viec.xong(phiên, None, id, lần nhận) rồi xóa việc khỏi bảng (thân việc nền nhỏ: lam_xoa_anh / lam_dong_bo / lam_doc_bia —
/// `p.delete(viec.xong(...))`): sự kiện `viec` phát với trạng thái `xong` trước khi xóa, cùng giao dịch. Không còn giữ việc →
/// false, không ghi gì.
pub(crate) async fn xong_va_xoa<P: PhatViec>(p: &mut P, id: i64, lan_nhan: i32) -> Result<bool, P::Loi> {
    if dang_giu(p, id, lan_nhan).await?.is_none() {
        return Ok(false);
    }
    // viec.xong: ket_qua trống, tiến độ 100; nhat_ky_truc_tiep = None qua ORM (JSON null khi đang có giá trị, trống thì để trống)
    sqlx::query(
        "UPDATE viec SET trang_thai = 'xong', ket_qua = NULL, tien_do = 100, xong_luc = now(), han_thue = NULL,
            nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END
          WHERE id = $1",
    )
    .bind(id)
    .execute(p.kn())
    .await?;
    p.phat(id).await?;
    sqlx::query("DELETE FROM viec WHERE id = $1").bind(id).execute(p.kn()).await?;
    Ok(true)
}

/// viec.tra_qua_han(phiên, sau_giay): việc quá hạn thuê hơn `sau_giay` giây → về `cho` (câu CAU_VE_HANG), đủ lượt thì `loi` → số việc
/// đã đổi.
pub(crate) async fn tra_qua_han<P: PhatViec>(p: &mut P, sau_giay: i64) -> Result<usize, P::Loi> {
    let cac: Vec<(i64, i32)> = sqlx::query_as(QUA_HAN_LAU).bind(sau_giay).fetch_all(p.kn()).await?;
    for &(id, so_lan) in &cac {
        if so_lan >= SO_LAN_TOI_DA {
            ngung(p, id, so_lan).await?;
        } else {
            ve_hang(p.kn(), id, CAU_VE_HANG).await?;
            p.phat(id).await?;
        }
    }
    Ok(cac.len())
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn so_lan_toi_da_trong_cau_khop_hang() {
        for c in HONG_HAN {
            assert!(c.contains(&format!("so_lan_nhan >= {SO_LAN_TOI_DA} ")), "{c}");
        }
    }

    #[test]
    fn hai_ban_cau_nhan_chi_khac_loc_dia_ban() {
        for [mot, hai] in [HONG_HAN, CHO_NHAN] {
            assert_eq!(hai.replacen(" AND dia_ban_id = $4", "", 1), mot);
            assert!(!mot.contains("$4"));
        }
    }
}
