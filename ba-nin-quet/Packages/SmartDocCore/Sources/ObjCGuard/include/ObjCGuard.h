#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Chạy block và trả về NSException nếu có. Swift không bắt được NSException, nên không có lớp này
/// một lỗi kiểm tra tham số của framework sẽ làm cả app thoát.
NSException * _Nullable SDCatchException(NS_NOESCAPE void (^block)(void));

NS_ASSUME_NONNULL_END
