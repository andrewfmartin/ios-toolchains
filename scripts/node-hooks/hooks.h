#pragma once
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
// Callbacks may run concurrently. No re-entry, throwing or calls into V8.
// Begin before constructing allocators. Any outstanding capture, including
// an allocator constructed without hooks, prevents session admission.
// reserve precedes allocation. commit consumes the reservation, including
// rollback on NULL or rejection. External memory is owned by the caller.
struct node_memory_hooks_v1 {
  void *context;
  int (*reserve)(void *, size_t, int external);
  int (*commit)(void *, void *, size_t, int external);
  void (*release)(void *, void *, size_t, int external);
};
__attribute__((visibility("default")))
int node_memory_begin_v1(const struct node_memory_hooks_v1 *);
__attribute__((visibility("default")))
int node_memory_end_v1(void *);
#ifdef __cplusplus
}
#endif

// Optional command-isolate policy. Samples live bytes at command boundaries
// and on both sides of GC. A zero return latches a failed command, including
// when a later sample fits. No JS, V8, allocation or re-entry in the callback.
// This is not a hard heap limit or a worker allocation interceptor.
#ifdef __cplusplus
extern "C"
#endif
__attribute__((visibility("default")))
int node_memory_begin_v2(const struct node_memory_hooks_v1 *,
                         int (*heap)(void *, size_t));
