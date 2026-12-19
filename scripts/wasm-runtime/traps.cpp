#include <__verbose_abort>
#include "abort_message.h"
extern "C" void __abort_message(const char*, ...) { __builtin_trap(); }
_LIBCPP_BEGIN_NAMESPACE_STD
void __libcpp_verbose_abort(const char*, ...) noexcept { __builtin_trap(); }
_LIBCPP_END_NAMESPACE_STD

#if defined(__wasm32__)
// Instantiate the byte string without pulling string.cpp's floating-point
// formatting routines and the WASI stdio exit hook into no-import modules.
#include <string>
template class std::basic_string<char>;
template std::string& std::string::__assign_no_alias<true>(const char*, size_t);
template std::string& std::string::__assign_no_alias<false>(const char*, size_t);
#endif
