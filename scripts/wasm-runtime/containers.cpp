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
extern "C" double matrix_text(size_t length, size_t rows, size_t cols) {
    if (!length || length > sizeof bytes || !rows || !cols || rows > 4096 / cols)
        return -1;
    std::vector<double> values;
    values.reserve(rows * cols);
    std::string_view input(bytes, length);
    while (true) {
        const auto end = input.find(',');
        const auto field = input.substr(0, end);
        if (field.empty() || values.size() == rows * cols) return -2;
        uint32_t value;
        auto result = std::from_chars(field.data(), field.data() + field.size(), value);
        if (result.ec != std::errc{} || result.ptr != field.data() + field.size()) return -3;
        values.push_back(value);
        if (end == input.npos) break;
        input.remove_prefix(end + 1);
    }
    if (values.size() != rows * cols) return -2;
    CFI_CDESC_T(2) view{};
    CFI_index_t shape[] = {CFI_index_t(rows), CFI_index_t(cols)};
    if (CFI_establish(&view, values.data(), CFI_attribute_other, CFI_type_double, 0, 2, shape))
        return -4;
    return runtime_matrix(&view);
}
