// Chỉ nạp vào tiến trình thử. Giới hạn lỗi vào đúng file nguồn ZIP hoặc file PDF tạm của ca thử.
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static struct stat input;
static int enabled;
static atomic_int read_count;
static char pdf_dir[PATH_MAX];
static atomic_int write_count;
static atomic_int shortened;

__attribute__((constructor)) static void find_test_input(void) {
    const char *source = getenv("SMARTDOC_ZIP_TEST_INPUT");
    enabled = source && stat(source, &input) == 0;
    const char *output = getenv("SMARTDOC_TEST_PDF_DIR");
    if (output && !realpath(output, pdf_dir)) pdf_dir[0] = '\0';
}

static ssize_t test_read(int fd, void *bytes, size_t count) {
    struct stat file;
    if (enabled && count > 0 && fstat(fd, &file) == 0 &&
        input.st_dev == file.st_dev && input.st_ino == file.st_ino &&
        atomic_fetch_add(&read_count, 1) > 0) {
        errno = EIO;
        return -1;
    }
    return read(fd, bytes, count);
}

__attribute__((used, section("__DATA,__interpose")))
static const struct { const void *replacement; const void *original; } read_mapping = {
    (const void *)test_read, (const void *)read
};

static ssize_t test_write(int fd, const void *bytes, size_t count) {
    char file[PATH_MAX];
    if (!pdf_dir[0] || fcntl(fd, F_GETPATH, file) != 0)
        return write(fd, bytes, count);
    size_t length = strlen(pdf_dir);
    const char prefix[] = "/.batch.pdf.";
    if (strncmp(file, pdf_dir, length) != 0 || strncmp(file + length, prefix, sizeof(prefix) - 1) != 0)
        return write(fd, bytes, count);
    if (atomic_fetch_add(&write_count, 1) == 0) {
        errno = EINTR;
        return -1;
    }
    if (count <= 64) return write(fd, bytes, count);
    ssize_t written = write(fd, bytes, 64);
    if (written > 0) atomic_store(&shortened, 1);
    return written;
}

__attribute__((destructor)) static void report_short_write(void) {
    if (atomic_load(&shortened)) {
        const char message[] = "Injected positive short write\n";
        write(STDERR_FILENO, message, sizeof(message) - 1);
    }
}

__attribute__((used, section("__DATA,__interpose")))
static const struct { const void *replacement; const void *original; } write_mapping = {
    (const void *)test_write, (const void *)write
};
