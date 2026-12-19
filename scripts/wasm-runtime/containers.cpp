#include <new>
#include <vector>
#include <string>
#include <numeric>
#include <cstdint>
static_assert(sizeof(void*)==8 && sizeof(long)==8 && sizeof(size_t)==8 && SIZE_MAX==~size_t{0});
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
