//! Vòng nhận kết nối và tắt êm.

use std::sync::Arc;
use std::time::Duration;

use axum::body::Body;
use hyper::Request;
use hyper::body::Incoming;
use hyper::server::conn::http1;
use hyper_util::rt::{TokioIo, TokioTimer};
use hyper_util::server::graceful::GracefulShutdown;
use tokio::net::TcpListener;
use tower_service::Service;

use crate::{TuIp, UngDung, ghi, router, so_do};

/// Chờ yêu cầu đang dở khi tắt — như timeout_graceful_shutdown của uvicorn (__main__.GRACEFUL_SHUTDOWN_SECONDS): kết nối SSE mở mãi không giữ máy lại.
const HAN_DUNG: Duration = Duration::from_secs(5);
/// Chờ dòng đầu của một yêu cầu, kể cả lúc kết nối đang rỗi.
const HAN_DAU: Duration = Duration::from_secs(75);
/// Chờ ghi số đo lần cuối khi tắt: CSDL chết thì bể kết nối chờ đủ HAN_KET_NOI (2 giây, csdl.rs) mới báo
/// hết kết nối — cộng với 5 giây chờ kết nối mở mãi (HAN_DUNG) là tắt máy mất ~7 giây, vượt giới hạn
/// test `tat_em` (< 7 giây). Ghi này chỉ là cố gắng lần cuối nên cắt ở 1 giây, tắt máy tối đa ~6 giây.
const HAN_GHI_CUOI: Duration = Duration::from_secs(1);

pub async fn chay(app: Arc<UngDung>, nghe: TcpListener, dung: impl Future<Output = ()>) {
    let su_kien = Arc::clone(&app.su_kien);
    // Số đo (PC-1): tiến trình mới đếm lại từ đầu — xóa hàng cũ rồi ghi theo chu kỳ; ghi hỏng chỉ ghi nhật ký, không làm hỏng máy chủ.
    let ung = Arc::clone(&app);
    tokio::spawn(async move {
        so_do::SoDo::xoa_cu(&ung.be).await;
        let mut moi = tokio::time::interval(Duration::from_secs(so_do::GHI_GIAY));
        loop {
            moi.tick().await;
            ung.so_do.ghi_xuong(&ung.be).await;
        }
    });
    let router = router(Arc::clone(&app));
    let em = GracefulShutdown::new();
    tokio::pin!(dung);
    loop {
        let (luong, tu) = tokio::select! {
            r = nghe.accept() => match r {
                Ok(x) => x,
                Err(e) => {
                    ghi!("không nhận được kết nối: {}", e.kind());
                    tokio::time::sleep(Duration::from_millis(100)).await; // hết mô tả tệp: chờ kết nối khác đóng
                    continue;
                }
            },
            () = &mut dung => break,
        };
        let _ = luong.set_nodelay(true);
        let router = router.clone();
        let dv = hyper::service::service_fn(move |mut yc: Request<Incoming>| {
            yc.extensions_mut().insert(TuIp(tu.ip()));
            router.clone().call(yc.map(Body::new))
        });
        let noi = http1::Builder::new()
            .timer(TokioTimer::new())
            .header_read_timeout(HAN_DAU)
            .serve_connection(TokioIo::new(luong), dv);
        let noi = em.watch(noi);
        tokio::spawn(async move {
            let _ = noi.await; // lỗi ở đây là phía gọi ngắt
        });
    }
    drop(nghe);
    su_kien.tat(); // luồng sự kiện mở mãi: đóng ngay, không chờ hết hạn
    // Số đo: ghi lần cuối (cố gắng) trước khi tắt, tối đa HAN_GHI_CUOI — không để CSDL chậm/chết giữ máy lại.
    let _ = tokio::time::timeout(HAN_GHI_CUOI, app.so_do.ghi_xuong(&app.be)).await;
    tokio::select! {
        () = em.shutdown() => {}
        () = tokio::time::sleep(HAN_DUNG) => ghi!("tắt khi còn kết nối mở"),
    }
}
