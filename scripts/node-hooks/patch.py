from pathlib import Path
import sys
import shutil

here = Path(__file__).resolve().parent
src = Path(sys.argv[1]) / 'src'
header = src / 'node_internals.h'
impl = src / 'api/environment.cc'
h, c = header.read_text(), impl.read_text()


def sub(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


h = sub(h, "struct sockaddr;", '#include "hooks.inc"\nstruct sockaddr;')
h = sub(h, 'virtual void RegisterPointer(void* data, size_t size) {',
        '''node_memory::Capture memory_;
  virtual bool RegisterPointer(void* data, size_t size) {
    if (!memory_.external(data, size)) return false;''')
h = sub(h, '  }\n  virtual void UnregisterPointer(void* data, size_t size) {',
        '''    return true;
  }
  virtual void UnregisterPointer(void* data, size_t size) {
    memory_.release(data, size, 1);''')
h = sub(h, 'void RegisterPointer(void* data, size_t size) override;',
        'bool RegisterPointer(void* data, size_t size) override;')
c = sub(c, 'void DebuggingArrayBufferAllocator::RegisterPointer(',
        'bool DebuggingArrayBufferAllocator::RegisterPointer(')
c = sub(c, '  NodeArrayBufferAllocator::RegisterPointer(data, size);\n  RegisterPointerInternal(data, size);',
        '''  if (!NodeArrayBufferAllocator::RegisterPointer(data, size)) return false;
  RegisterPointerInternal(data, size);
  return true;''')
for method, zero in [('Allocate', 'true'), ('AllocateUninitialized', 'false')]:
    c = sub(c, f'allocator_->{method}(size);',
            f'memory_.allocate(allocator_.get(), size, {zero});')
anchor = 'void NodeArrayBufferAllocator::Free(void* data, size_t size) {'
c = sub(c, anchor, anchor + '\n  memory_.release(data, size, 0);')
for name in ['hooks.inc', 'hooks.h']:
    shutil.copy(here / name, src / name)
header.write_text(h)
impl.write_text(c + '\n' + (here / 'api.inc').read_text())
