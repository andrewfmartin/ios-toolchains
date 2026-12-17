#include "hooks.h"
#include <mutex>
namespace node_memory {
struct State {
  std::mutex mutex;
  node_memory_hooks_v1 hooks{};
  size_t users = 0;
};
inline State& state() {
  static State s;
  return s;
}
class Capture {
  node_memory_hooks_v1 h{};
 public:
  Capture() {
    auto& s = state();
    std::lock_guard<std::mutex> lock(s.mutex);
    h = s.hooks;
    if (h.context) ++s.users;
  }
  Capture(const Capture&) = delete;
  Capture& operator=(const Capture&) = delete;
  ~Capture() {
    if (!h.context) return;
    auto& s = state();
    std::lock_guard<std::mutex> lock(s.mutex);
    --s.users;
  }
  template<class A> void* allocate(A* allocator, size_t size, bool zero) {
    if (h.context && !h.reserve(h.context,size,0)) return nullptr;
    void* p = zero ? allocator->Allocate(size) : allocator->AllocateUninitialized(size);
    if (h.context && !h.commit(h.context,p,size,0)) {
      if (p) allocator->Free(p,size);
      return nullptr;
    }
    return p;
  }
  bool external(void* p, size_t n) {
    return !h.context || (p && h.reserve(h.context,n,1) && h.commit(h.context,p,n,1));
  }
  void release(void* p, size_t n, int external) {
    if (p && h.context) h.release(h.context,p,n,external);
  }
};
}
