#pragma once
#include <new>
#include "hooks.h"
#include <mutex>
namespace node_memory {
struct State {
  std::mutex mutex;
  node_memory_hooks_v1 hooks{};
  int (*heap)(void*, size_t) = nullptr;
  size_t users = 0;
};
inline State& state() {
  static State s;
  return s;
}
class Capture {
  node_memory_hooks_v1 h{};
  int (*heap_)(void*, size_t) = nullptr;
 public:
  bool monitors_heap() const { return heap_ != nullptr; }
  bool admit(size_t bytes) const { return heap_ && heap_(h.context, bytes) == 1; }
  Capture() {
    auto& s = state();
    std::lock_guard<std::mutex> lock(s.mutex);
    h = s.hooks;
    heap_ = s.heap;
    // An allocator snapshots its callbacks for life. Even a hookless
    // allocator must retire before a governed session can begin.
    ++s.users;
  }
  Capture(const Capture&) = delete;
  Capture& operator=(const Capture&) = delete;
  ~Capture() {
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
  bool enabled() const { return h.context != nullptr; }
  bool external(void* p, size_t n) {
    return !h.context || (p && h.reserve(h.context,n,1) && h.commit(h.context,p,n,1));
  }
  void release(void* p, size_t n, int external) {
    if (p && h.context) h.release(h.context,p,n,external);
  }
};
}
namespace node_memory {
// The store, not the originating isolate, owns this capture. Its destructor
// keeps end() from succeeding during the original release callback.
template<class Deleter> struct External {
  Capture capture;
  Deleter deleter;
  void* hint;
  External(Deleter d,void* h):deleter(d),hint(h){}
  static External* create(void* p,size_t n,Deleter d,void* h) {
    auto* ticket=new(std::nothrow) External(d,h);
    if (ticket && ticket->capture.external(p,n)) return ticket;
    d(p,n,h);
    delete ticket;
    return nullptr;
  }
  static void dispose(void* p,size_t n,void* h) {
    auto* ticket=static_cast<External*>(h);
    ticket->capture.release(p,n,1);
    ticket->deleter(p,n,ticket->hint);
    delete ticket;
  }
};
}
