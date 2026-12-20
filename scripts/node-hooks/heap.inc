#pragma once
#include "hooks.inc"
#include "v8.h"

namespace node_memory {
// Construct inside the locked command isolate. GC may occur synchronously
// within a single JS call. Never throw, stop V8 or execute JS from a GC hook.
class CommandHeap {
  Capture policy;
  v8::Isolate* isolate;
  bool refused = false;

  void sample() {
    v8::HeapStatistics stats;
    isolate->GetHeapStatistics(&stats);
    if (!policy.admit(stats.used_heap_size())) refused = true;
  }
  static void observe(v8::Isolate*, v8::GCType, v8::GCCallbackFlags, void* data) {
    static_cast<CommandHeap*>(data)->sample();
  }

 public:
  explicit CommandHeap(v8::Isolate* current) : isolate(current) {
    if (!policy.monitors_heap()) return;
    sample();
    isolate->AddGCPrologueCallback(observe, this);
    isolate->AddGCEpilogueCallback(observe, this);
  }
  ~CommandHeap() {
    if (!policy.monitors_heap()) return;
    isolate->RemoveGCEpilogueCallback(observe, this);
    isolate->RemoveGCPrologueCallback(observe, this);
  }
  bool allowed() const { return !refused; }
  bool finish() {
    if (policy.monitors_heap()) sample();
    return allowed();
  }
};
}
