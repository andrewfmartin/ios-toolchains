#include "hooks.inc"
#include "api.inc"
#include <cassert>
#include <cstdlib>
#include <thread>
struct Alloc {
  void* Allocate(size_t n) { return calloc(n,1); }
  void* AllocateUninitialized(size_t n) { return n==3 ? nullptr : malloc(n); }
  void Free(void* p,size_t) { free(p); }
};
int main() {
  size_t used[2]={};
  node_memory_hooks_v1 h{
    used,
    [](void* c,size_t n,int i)->int {
      auto& u=static_cast<size_t*>(c)[i];
      if(n>8-u) return 0;
      u+=n; return 1;
    },
    [](void* c,void* p,size_t n,int i)->int {
      if(!p) static_cast<size_t*>(c)[i]-=n;
      return p!=nullptr;
    },
    [](void* c,void*,size_t n,int i){ static_cast<size_t*>(c)[i]-=n; }
  };
  {
    node_memory::Capture preexisting;
    assert(!preexisting.enabled());
    std::thread admission([&]{ assert(!node_memory_begin_v1(&h)); });
    admission.join();
    Alloc a;
    void* p = preexisting.allocate(&a, 9, true);
    assert(p && !used[0]);
    a.Free(p, 9);
  }
  assert(node_memory_begin_v1(&h) && !node_memory_begin_v1(&h));
  {
    Alloc a;
    node_memory::Capture main;
    assert(!main.allocate(&a,3,false));
    void* p=main.allocate(&a,8,true);
    assert(p && !*static_cast<char*>(p));
    std::thread worker([&]{
      node_memory::Capture child;
      assert(!child.allocate(&a,1,false));
      assert(child.external(&a,8) && !child.external(&main,1));
      child.release(&a,8,1);
    });
    worker.join();
    assert(!node_memory_end_v1(used));
    main.release(p,8,0);
    a.Free(p,8);
  }
  using Ticket = node_memory::External<void(*)(void*,size_t,void*)>;
  int freed=0;
  auto release=[](void*,size_t,void* hint){ ++*static_cast<int*>(hint); };
  auto* ticket=Ticket::create(&h,8,release,&freed);
  assert(ticket && !node_memory_end_v1(used));
  assert(!Ticket::create(&used,1,release,&freed) && freed==1);
  std::thread transferred([&]{Ticket::dispose(&h,8,ticket);});
  transferred.join();
  assert(freed==2);
  assert(!used[0] && !used[1] && node_memory_end_v1(used));
  assert(node_memory_begin_v1(&h));
  assert(!node_memory_end_v1(&h));
  assert(node_memory_end_v1(used));
}
