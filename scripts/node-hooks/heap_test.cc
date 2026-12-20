// Load in a disposable host Node process. Use the actual isolate and force
// collection within one command so the boundary samples alone would pass.
#include "node.h"
#include "heap.inc"
#include "api.inc"
#include <cassert>

namespace {
struct Result {
  size_t limit, peak, last, samples;
};
void exercise(const v8::FunctionCallbackInfo<v8::Value>& args) {
  auto* isolate = args.GetIsolate();
  auto context = isolate->GetCurrentContext();
  assert(args.Length() == 1 && args[0]->IsFunction());
  isolate->LowMemoryNotification();
  v8::HeapStatistics stats;
  isolate->GetHeapStatistics(&stats);
  Result result{stats.used_heap_size() + (4u << 20), 0, 0, 0};
  node_memory_hooks_v1 hooks{
    &result, [](void*,size_t,int){return 0;},
    [](void*,void*,size_t,int){return 0;}, [](void*,void*,size_t,int){}};
  assert(!node_memory_begin_v2(&hooks, nullptr));
  assert(node_memory_begin_v2(&hooks, [](void* p, size_t used) -> int {
    auto& r = *static_cast<Result*>(p);
    r.last = used;
    if (used > r.peak) r.peak = used;
    ++r.samples;
    return used > 0 && used <= r.limit;
  }));
  bool ok;
  {
    node_memory::CommandHeap heap(isolate);
    assert(heap.allowed() && !node_memory_end_v1(&result));
    auto fn = args[0].As<v8::Function>();
    auto value = fn->Call(context, v8::Undefined(isolate), 0, nullptr);
    assert(!value.IsEmpty());
    isolate->LowMemoryNotification();
    ok = heap.finish();
    assert(result.samples >= 4 && result.last <= result.limit);
    assert(ok == (result.peak <= result.limit));
  }
  assert(node_memory_end_v1(&result));
  size_t count = result.samples;
  isolate->LowMemoryNotification();
  assert(count == result.samples);
  args.GetReturnValue().Set(ok);
}
void init(v8::Local<v8::Object> exports) {
  NODE_SET_METHOD(exports, "exercise", exercise);
}
}
NODE_MODULE(NODE_GYP_MODULE_NAME, init)
