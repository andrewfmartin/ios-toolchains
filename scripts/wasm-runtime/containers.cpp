#include <new>
#include <vector>
#include <string>
#include <numeric>
#include <cstdint>
static_assert(sizeof(void*)==sizeof(size_t) && sizeof(long)==sizeof(size_t) && SIZE_MAX==~size_t{0});
extern "C" size_t transform(size_t n) {
  std::vector<size_t> v(n);
  std::iota(v.begin(),v.end(),1);
  return std::accumulate(v.begin(),v.end(),size_t{0});
}
extern "C" size_t append(size_t n) {
 std::string s(n, 'x');
 s.append("42");
 return s.size()+s[n]+s[n+1];
}
extern "C" int reserve(size_t bytes) {
    void *p = ::operator new(bytes, std::nothrow);
    if (!p) return 0;
    ::operator delete(p);
    return 1;
}

// Parse into owned storage before lending a rank-two view to Flang. The
// descriptor never escapes the vector lifetime. No locale or host I/O.
#include <charconv>
#include <string_view>
#include <ISO_Fortran_binding.h>
extern "C" double runtime_matrix(const CFI_cdesc_t *);

static char bytes[65536];
extern "C" char *matrix_input() { return bytes; }
#include <cmath>
#include <cstring>
#include <type_traits>
template<class Scalar>
static double matrix(size_t length, size_t rows, size_t cols) {
    if (!length || length > sizeof bytes || !rows || !cols || rows > 4096 / cols)
        return -1;
    std::vector<double> values;
    values.reserve(rows * cols);
    std::string_view input(bytes, length);
    while (true) {
        const auto end = input.find(',');
        const auto field = input.substr(0, end);
        if (field.empty() || values.size() == rows * cols) return -2;
        Scalar value;
        auto result = std::from_chars(field.data(), field.data() + field.size(), value);
        if (result.ec != std::errc{} || result.ptr != field.data() + field.size() ||
            !std::isfinite(value)) return -3;
        values.push_back(value);
        if (end == input.npos) break;
        input.remove_prefix(end + 1);
    }
    if (values.size() != rows * cols) return -2;
    CFI_CDESC_T(2) view{};
    CFI_index_t shape[] = {CFI_index_t(rows), CFI_index_t(cols)};
    if (CFI_establish(&view, values.data(), CFI_attribute_other, CFI_type_double, 0, 2, shape))
        return -4;
    const double result = runtime_matrix(&view);
    if constexpr (std::is_same_v<Scalar, double>) {
        if (!std::isfinite(result)) return -5;
        char scratch[32];
        auto text = std::to_chars(scratch, scratch + sizeof scratch, result);
        if (text.ec != std::errc{}) return -6;
        const auto size = text.ptr - scratch;
        std::memcpy(bytes, scratch, size);
        return size;
    }
    return result;
}

extern "C" double matrix_text(size_t length, size_t rows, size_t cols) {
    return matrix<uint32_t>(length, rows, cols);
}

// Positive byte count on success. Invalid input leaves the buffer untouched.
extern "C" int matrix_decimal(size_t length, size_t rows, size_t cols) {
    return static_cast<int>(matrix<double>(length, rows, cols));
}
