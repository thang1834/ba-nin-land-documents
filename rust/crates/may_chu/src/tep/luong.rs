//! Thân trả lời đọc dần từ một tệp đã mở, từng khúc 64 KB (như FileResponse của Starlette): không đọc cả tệp vào bộ nhớ. Người tải ngắt
//! giữa chừng thì hyper bỏ thân → tệp đóng ngay (không chờ bộ gom rác như luồng của bản Python). Tệp ngắn hơn số byte đã hứa → lỗi, kết
//! nối đứt (như h11 báo thiếu byte so với Content-Length).

use std::io;
use std::pin::Pin;
use std::task::{Context, Poll};

use axum::body::Bytes;
use http_body::{Frame, SizeHint};
use tokio::fs::File;
use tokio::io::{AsyncRead, ReadBuf};

const KHUC: usize = 64 * 1024;

pub struct LuongTep {
    tep: File,
    con: u64,
    dem: Vec<u8>,
}

impl LuongTep {
    /// `co` byte từ vị trí hiện tại của tệp.
    pub fn moi(tep: std::fs::File, co: u64) -> Self {
        Self {
            tep: File::from_std(tep),
            con: co,
            dem: vec![0; KHUC],
        }
    }
}

impl http_body::Body for LuongTep {
    type Data = Bytes;
    type Error = io::Error;

    fn poll_frame(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, io::Error>>> {
        let me = self.get_mut();
        if me.con == 0 {
            return Poll::Ready(None);
        }
        let n = usize::try_from(me.con).map_or(KHUC, |c| c.min(KHUC));
        let mut rb = ReadBuf::new(&mut me.dem[..n]);
        match Pin::new(&mut me.tep).poll_read(cx, &mut rb) {
            Poll::Pending => Poll::Pending,
            Poll::Ready(Err(e)) => Poll::Ready(Some(Err(e))),
            Poll::Ready(Ok(())) => {
                let doc = rb.filled();
                if doc.is_empty() {
                    return Poll::Ready(Some(Err(io::ErrorKind::UnexpectedEof.into())));
                }
                me.con -= doc.len() as u64;
                Poll::Ready(Some(Ok(Frame::data(Bytes::copy_from_slice(doc)))))
            }
        }
    }

    fn is_end_stream(&self) -> bool {
        self.con == 0
    }

    fn size_hint(&self) -> SizeHint {
        SizeHint::with_exact(self.con)
    }
}

#[cfg(test)]
mod test {
    use axum::body::{Body, to_bytes};

    use super::*;

    #[tokio::test]
    async fn doc_du_va_bao_thieu_byte() {
        let p = std::env::temp_dir().join(format!("banin_luong_{}", std::process::id()));
        let noi_dung: Vec<u8> = (0..200_000u32).map(|i| (i % 251) as u8).collect();
        std::fs::write(&p, &noi_dung).unwrap();
        let l = LuongTep::moi(std::fs::File::open(&p).unwrap(), noi_dung.len() as u64);
        assert_eq!(http_body::Body::size_hint(&l).exact(), Some(200_000));
        assert_eq!(to_bytes(Body::new(l), usize::MAX).await.unwrap(), noi_dung);
        let l = LuongTep::moi(std::fs::File::open(&p).unwrap(), noi_dung.len() as u64 + 1);
        assert!(to_bytes(Body::new(l), usize::MAX).await.is_err());
        std::fs::remove_file(&p).unwrap();
    }
}
