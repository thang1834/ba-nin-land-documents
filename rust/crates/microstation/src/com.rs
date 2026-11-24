//! Gọi COM muộn (IDispatch) đủ cho phiên MicroStation: tạo đối tượng ngoài tiến trình (`DispatchEx`), lấy / đặt thuộc tính, gọi hàm, đọc
//! đối tượng con và chuỗi. Chuyển từ rust/thu-nghiem/dgn (bỏ phần quét phần tử: Point3d, SAFEARRAY).
//!
//! Vì sao `unsafe`: COM chỉ gọi được qua con trỏ giao diện của hệ điều hành (crate `windows` khai các hàm này là `unsafe`), và kết quả
//! `VARIANT` là union — đọc trường nào phải theo `vt`. Mọi `unsafe` của crate nằm ở đây và ở `tien_trinh`; phần ngoài chỉ thấy kiểu an
//! toàn ([`DoiTuong`], [`GiaTri`], [`LoiCom`]).
#![allow(unsafe_code)]

use std::cell::RefCell;
use std::collections::HashMap;
use std::mem::ManuallyDrop;
use std::time::Duration;

use windows::Win32::Foundation::{RPC_E_CALL_REJECTED, RPC_E_DISCONNECTED, RPC_E_SERVERCALL_RETRYLATER, VARIANT_BOOL};
use windows::Win32::System::Com::{
    CLSCTX, CLSCTX_LOCAL_SERVER, CLSIDFromProgID, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx, CoUninitialize,
    DISPATCH_FLAGS, DISPATCH_METHOD, DISPATCH_PROPERTYGET, DISPATCH_PROPERTYPUT, DISPPARAMS, EXCEPINFO, IDispatch,
};
use windows::Win32::System::Ole::DISPID_PROPERTYPUT;
use windows::Win32::System::Variant::{VARIANT, VT_BOOL, VT_BSTR, VT_DISPATCH, VT_EMPTY, VT_NULL, VT_UNKNOWN};
use windows::core::{BSTR, GUID, HSTRING, Interface, PCWSTR};

/// Máy chủ COM đã chết (bị tắt, sập): RPC_S_SERVER_UNAVAILABLE, RPC_S_CALL_FAILED, RPC_S_CALL_FAILED_DNE.
const HR_RPC_CHET: [u32; 3] = [0x8007_06BA, 0x8007_06BE, 0x8007_06BF];
/// MicroStation bận (hộp thoại, đang xuất): thử lại tới ~5 giây rồi báo.
const LAN_THU_LAI: u32 = 50;
const NGHI_THU_LAI: Duration = Duration::from_millis(100);
/// LCID en-US cho GetIDsOfNames / Invoke (pywin32 dùng LOCALE_USER_DEFAULT; tên thành viên MicroStation không đổi theo ngôn ngữ).
const LCID: u32 = 0x0409;

#[derive(Debug, Clone)]
pub enum LoiCom {
    KhongTao(String),
    KhongCoTen(String, String),
    /// Lỗi do chính ứng dụng ném ra (DISP_E_EXCEPTION kèm EXCEPINFO).
    UngDung {
        ten: String,
        mo_ta: String,
        ma: u32,
    },
    MatKetNoi(String),
    Ban(String),
    Goi(String, String),
    SaiKieu(String, &'static str),
}

impl std::fmt::Display for LoiCom {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LoiCom::KhongTao(e) => f.write_str(e),
            LoiCom::KhongCoTen(ten, e) => write!(f, "đối tượng COM không có \"{ten}\": {e}"),
            LoiCom::UngDung { ten, mo_ta, ma } => write!(f, "{ten}: {mo_ta} (0x{ma:08X})"),
            LoiCom::MatKetNoi(ten) => write!(f, "mất kết nối với MicroStation khi gọi \"{ten}\" (bị tắt hoặc sập)"),
            LoiCom::Ban(ten) => write!(f, "MicroStation bận, từ chối \"{ten}\" sau khi thử lại"),
            LoiCom::Goi(ten, e) => write!(f, "gọi \"{ten}\" lỗi: {e}"),
            LoiCom::SaiKieu(ten, can) => write!(f, "\"{ten}\" không trả về {can}"),
        }
    }
}

impl LoiCom {
    /// MicroStation đã chết: phiên không dùng tiếp được.
    pub fn mat_ket_noi(&self) -> bool {
        matches!(self, LoiCom::MatKetNoi(_))
    }
}

fn chu_loi(e: &windows::core::Error) -> String {
    let m = e.message();
    let m = m.trim();
    if m.is_empty() {
        format!("0x{:08X}", e.code().0)
    } else {
        format!("{m} (0x{:08X})", e.code().0)
    }
}

/// Một vòng CoInitializeEx / CoUninitialize cho luồng hiện tại (STA như pywin32). Không Send: COM STA gắn với luồng đã mở.
pub struct PhongCom(std::marker::PhantomData<*const ()>);

impl PhongCom {
    pub fn mo() -> Result<Self, LoiCom> {
        // SAFETY: gọi hàm Win32 không tham số con trỏ; mỗi lần thành công (S_OK / S_FALSE) được cân bằng bằng CoUninitialize ở Drop.
        unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED) }
            .ok()
            .map_err(|e| LoiCom::KhongTao(chu_loi(&e)))?;
        Ok(Self(std::marker::PhantomData))
    }
}

impl Drop for PhongCom {
    fn drop(&mut self) {
        // SAFETY: cân bằng CoInitializeEx thành công ở `mo`, cùng luồng (PhongCom không Send).
        unsafe { CoUninitialize() };
    }
}

thread_local! {
    // (loại đối tượng, tên) → DISPID: mỗi `loai` là một giao diện của thư viện kiểu MicroStation, DISPID cố định theo giao diện; chỉ hỏi
    // GetIDsOfNames (một lượt đi-về sang tiến trình khác) một lần cho mỗi cặp.
    static DISPID: RefCell<HashMap<(&'static str, &'static str), i32>> = RefCell::new(HashMap::new());
}

/// Đối tượng COM + loại giao diện (chỉ dùng làm khóa nhớ DISPID).
#[derive(Clone)]
pub struct DoiTuong {
    d: IDispatch,
    loai: &'static str,
}

/// Giá trị trả về, chưa biết kiểu.
pub struct GiaTri {
    v: VARIANT,
    ten: &'static str,
}

impl DoiTuong {
    /// Như `win32com.client.DispatchEx(prog_id)`: máy chủ ngoài tiến trình (CLSCTX_LOCAL_SERVER).
    pub fn tao(prog_id: &str, loai: &'static str) -> Result<Self, LoiCom> {
        Self::tao_voi(prog_id, loai, CLSCTX_LOCAL_SERVER)
    }

    fn tao_voi(prog_id: &str, loai: &'static str, ctx: CLSCTX) -> Result<Self, LoiCom> {
        let loi = |e: windows::core::Error| LoiCom::KhongTao(chu_loi(&e));
        // SAFETY: HSTRING sống tới hết lời gọi; hàm chỉ đọc chuỗi.
        let clsid = unsafe { CLSIDFromProgID(&HSTRING::from(prog_id)) }.map_err(loi)?;
        // SAFETY: clsid hợp lệ, không gộp (punkouter None); kết quả là IDispatch có đếm tham chiếu do `windows` quản.
        let d: IDispatch = unsafe { CoCreateInstance(&clsid, None, ctx) }.map_err(loi)?;
        Ok(Self { d, loai })
    }

    fn dispid(&self, ten: &'static str) -> Result<i32, LoiCom> {
        if let Some(id) = DISPID.with(|m| m.borrow().get(&(self.loai, ten)).copied()) {
            return Ok(id);
        }
        let h = HSTRING::from(ten);
        let p = PCWSTR(h.as_ptr());
        let mut id = 0i32;
        // SAFETY: một tên (`p` trỏ vào `h` còn sống), một ô nhận DISPID.
        unsafe { self.d.GetIDsOfNames(&GUID::zeroed(), &raw const p, 1, LCID, &raw mut id) }.map_err(|e| {
            if da_chet(&e) {
                LoiCom::MatKetNoi(ten.to_string())
            } else {
                LoiCom::KhongCoTen(ten.to_string(), chu_loi(&e))
            }
        })?;
        DISPID.with(|m| m.borrow_mut().insert((self.loai, ten), id));
        Ok(id)
    }

    fn goi_tho(&self, ten: &'static str, co: DISPATCH_FLAGS, ts: &mut [VARIANT]) -> Result<GiaTri, LoiCom> {
        let id = self.dispid(ten)?;
        ts.reverse(); // rgvarg xếp ngược
        let mut id_put = DISPID_PROPERTYPUT;
        let dat = co == DISPATCH_PROPERTYPUT;
        let dp = DISPPARAMS {
            rgvarg: ts.as_mut_ptr(),
            rgdispidNamedArgs: if dat { &raw mut id_put } else { std::ptr::null_mut() },
            cArgs: u32::try_from(ts.len()).unwrap_or(0),
            cNamedArgs: u32::from(dat),
        };
        for _ in 0..LAN_THU_LAI {
            let mut kq = VARIANT::default();
            let mut ex = EXCEPINFO::default();
            // SAFETY: `dp` trỏ vào `ts` / `id_put` còn sống suốt lời gọi; kq / ex là ô nhận do ta sở hữu (VARIANT tự giải phóng khi Drop).
            let r = unsafe {
                self.d.Invoke(
                    id,
                    &GUID::zeroed(),
                    LCID,
                    co,
                    &raw const dp,
                    Some(&raw mut kq),
                    Some(&raw mut ex),
                    None,
                )
            };
            let Err(e) = r else {
                return Ok(GiaTri { v: kq, ten });
            };
            if e.code() == RPC_E_CALL_REJECTED || e.code() == RPC_E_SERVERCALL_RETRYLATER {
                std::thread::sleep(NGHI_THU_LAI);
                continue;
            }
            return Err(phan_loai(ten, &e, ex));
        }
        Err(LoiCom::Ban(ten.to_string()))
    }

    pub fn lay(&self, ten: &'static str) -> Result<GiaTri, LoiCom> {
        self.goi_tho(ten, DISPATCH_PROPERTYGET, &mut [])
    }

    pub fn goi(&self, ten: &'static str, mut ts: Vec<VARIANT>) -> Result<GiaTri, LoiCom> {
        self.goi_tho(ten, DISPATCH_METHOD | DISPATCH_PROPERTYGET, &mut ts)
    }

    pub fn dat(&self, ten: &'static str, v: VARIANT) -> Result<(), LoiCom> {
        self.goi_tho(ten, DISPATCH_PROPERTYPUT, &mut [v]).map(|_| ())
    }

    pub fn con(&self, ten: &'static str, loai: &'static str) -> Result<DoiTuong, LoiCom> {
        self.lay(ten)?.doi_tuong(loai)
    }
}

fn da_chet(e: &windows::core::Error) -> bool {
    #[allow(clippy::cast_sign_loss)]
    let ma = e.code().0 as u32;
    e.code() == RPC_E_DISCONNECTED || HR_RPC_CHET.contains(&ma)
}

#[allow(clippy::cast_sign_loss)]
fn phan_loai(ten: &str, e: &windows::core::Error, ex: EXCEPINFO) -> LoiCom {
    // Invoke trao quyền ba BSTR này cho bên gọi: lấy ra để chúng được giải phóng
    let mo_ta = ManuallyDrop::into_inner(ex.bstrDescription).to_string();
    drop(ManuallyDrop::into_inner(ex.bstrSource));
    drop(ManuallyDrop::into_inner(ex.bstrHelpFile));
    if da_chet(e) {
        return LoiCom::MatKetNoi(ten.to_string());
    }
    if !mo_ta.is_empty() || ex.scode != 0 || ex.wCode != 0 {
        let ma = if ex.scode != 0 { ex.scode as u32 } else { u32::from(ex.wCode) };
        return LoiCom::UngDung {
            ten: ten.to_string(),
            mo_ta: mo_ta.trim().to_string(),
            ma,
        };
    }
    LoiCom::Goi(ten.to_string(), chu_loi(e))
}

impl GiaTri {
    pub fn doi_tuong(self, loai: &'static str) -> Result<DoiTuong, LoiCom> {
        let vt = self.v.vt();
        if vt == VT_DISPATCH {
            // SAFETY: vt = VT_DISPATCH nên trường đang dùng của union là pdispVal; chỉ mượn rồi clone (AddRef).
            if let Some(d) = unsafe { &self.v.Anonymous.Anonymous.Anonymous.pdispVal }.as_ref() {
                return Ok(DoiTuong { d: d.clone(), loai });
            }
        }
        if vt == VT_UNKNOWN {
            // SAFETY: vt = VT_UNKNOWN nên trường đang dùng là punkVal; hỏi lại IDispatch như pywin32.
            if let Some(u) = unsafe { &self.v.Anonymous.Anonymous.Anonymous.punkVal }.as_ref() {
                let d = u.cast().map_err(|e| LoiCom::Goi(self.ten.to_string(), chu_loi(&e)))?;
                return Ok(DoiTuong { d, loai });
            }
        }
        Err(LoiCom::SaiKieu(self.ten.to_string(), "đối tượng"))
    }

    #[cfg_attr(not(test), allow(dead_code))]
    pub fn chu(&self) -> Result<String, LoiCom> {
        match self.v.vt() {
            // SAFETY: vt = VT_BSTR nên trường đang dùng là bstrVal; chỉ mượn để chép ra String.
            VT_BSTR => Ok(unsafe { &self.v.Anonymous.Anonymous.Anonymous.bstrVal }.to_string()),
            VT_EMPTY | VT_NULL => Ok(String::new()),
            _ => Err(LoiCom::SaiKieu(self.ten.to_string(), "chữ")),
        }
    }

    #[cfg_attr(not(test), allow(dead_code))]
    pub fn dung_sai(&self) -> Result<bool, LoiCom> {
        if self.v.vt() == VT_BOOL {
            // SAFETY: vt = VT_BOOL nên trường đang dùng là boolVal.
            let b: VARIANT_BOOL = unsafe { self.v.Anonymous.Anonymous.Anonymous.boolVal };
            return Ok(b.as_bool());
        }
        Err(LoiCom::SaiKieu(self.ten.to_string(), "đúng / sai"))
    }
}

/// Tham số chuỗi
pub fn chu(s: &str) -> VARIANT {
    VARIANT::from(BSTR::from(s))
}

/// Tham số đúng / sai
pub fn dung_sai(b: bool) -> VARIANT {
    VARIANT::from(b)
}

#[cfg(test)]
mod tests {
    use super::*;
    use windows::Win32::System::Com::CLSCTX_INPROC_SERVER;

    /// `Scripting.Dictionary` có trên mọi Windows nhưng chỉ trong tiến trình: gọi muộn thử với nó; `tao` (ngoài tiến trình) thì lỗi tạo.
    #[test]
    fn goi_muon_voi_scripting_dictionary() -> Result<(), LoiCom> {
        let _phong = PhongCom::mo()?;
        assert!(matches!(DoiTuong::tao("Khong.Co.Lop", "x"), Err(LoiCom::KhongTao(_))));
        assert!(matches!(DoiTuong::tao("Scripting.Dictionary", "x"), Err(LoiCom::KhongTao(_))));
        let d = DoiTuong::tao_voi("Scripting.Dictionary", "Dictionary", CLSCTX_INPROC_SERVER)?;
        d.dat("CompareMode", VARIANT::from(1))?;
        d.goi("Add", vec![chu("khóa"), chu("Nguyễn Văn Đ")])?;
        assert!(d.goi("Exists", vec![chu("khóa")])?.dung_sai()?);
        assert_eq!(d.goi("Item", vec![chu("khóa")])?.chu()?, "Nguyễn Văn Đ");
        assert!(matches!(d.lay("KhongCoTen"), Err(LoiCom::KhongCoTen(..))));
        assert!(matches!(d.lay("Count")?.chu(), Err(LoiCom::SaiKieu(..))));
        assert!(matches!(d.lay("Count")?.doi_tuong("x"), Err(LoiCom::SaiKieu(..))));
        let f = DoiTuong::tao_voi("Scripting.FileSystemObject", "FSO", CLSCTX_INPROC_SERVER)?;
        let loi = f.goi("GetFile", vec![chu("C:/khong/co/tep.dgn")]).err();
        assert!(matches!(loi, Some(LoiCom::UngDung { .. })), "{loi:?}");
        assert!(!dung_sai(true).is_empty());
        Ok(())
    }
}
