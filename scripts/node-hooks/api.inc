static int install_memory_policy(const node_memory_hooks_v1* h, int (*heap)(void*,size_t)) {
  if (!h || !h->context || !h->reserve || !h->commit || !h->release) return 0;
  auto& s = node_memory::state();
  std::lock_guard<std::mutex> lock(s.mutex);
  if (s.hooks.context || s.users) return 0;
  s.hooks = *h;
  s.heap = heap;
  return 1;
}
extern "C" int node_memory_end_v1(void* context) {
  auto& s = node_memory::state();
  std::lock_guard<std::mutex> lock(s.mutex);
  if (!context || s.hooks.context != context || s.users) return 0;
  s.hooks = {};
  s.heap = nullptr;
  return 1;
}
extern "C" int node_memory_begin_v1(const node_memory_hooks_v1* h) {
  return install_memory_policy(h, nullptr);
}
extern "C" int node_memory_begin_v2(const node_memory_hooks_v1* h,
                                     int (*heap)(void*, size_t)) {
  return heap && install_memory_policy(h, heap);
}
