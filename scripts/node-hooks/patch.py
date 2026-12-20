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
for name in ['hooks.inc', 'hooks.h', 'heap.inc']:
    shutil.copy(here / name, src / name)
header.write_text(h)
impl.write_text(c + '\n' + (here / 'api.inc').read_text())

# Upstream's direct external adoption is independent of the internal
# RegisterPointer debugging interface. Preserve the V8 deleter across transfer.
def edit(relative, edits):
    path = src / relative
    content = path.read_text()
    for old, new in edits:
        content = sub(content, old, new)
    path.write_text(content)


direct = '  return ArrayBuffer::NewBackingStore(data, byte_length, deleter, deleter_data);'
edit('util.cc', [(direct, '''  if (data != nullptr && byte_length != 0) {
    node_memory::Capture current;
    if (current.enabled()) {
      using Ticket = node_memory::External<BackingStore::DeleterCallback>;
      Ticket* ticket = Ticket::create(data, byte_length, deleter, deleter_data);
      if (ticket == nullptr) return nullptr;
      auto result = ArrayBuffer::NewBackingStore(
          data, byte_length, Ticket::dispose, ticket);
      if (!result) Ticket::dispose(data, byte_length, ticket);
      return result;
    }
  }
''' + direct)])
edit('crypto/crypto_util.cc', [
    ('  std::unique_ptr<BackingStore> store = ReleaseToBackingStore(env);',
     '  std::unique_ptr<BackingStore> store = ReleaseToBackingStore(env);\n  if (!store) return {};'),
    ('  Local<ArrayBuffer> ab = ToArrayBuffer(env);',
     '  Local<ArrayBuffer> ab = ToArrayBuffer(env);\n  if (ab.IsEmpty()) return {};')])
edit('crypto/crypto_kem.cc', [
    ('shared_key.ToArrayBuffer(env))', 'shared_buffer)'),
    ('ciphertext.ToArrayBuffer(env))', 'cipher_buffer)'),
    ('    Local<Object> output = Object::New(env->isolate());', '''    auto shared_buffer = shared_key.ToArrayBuffer(env);
    if (shared_buffer.IsEmpty()) return Nothing<void>();
    auto cipher_buffer = ciphertext.ToArrayBuffer(env);
    if (cipher_buffer.IsEmpty()) return Nothing<void>();
    Local<Object> output = Object::New(env->isolate());''')])
edit('node_sea.cc', [('  CHECK(store);', '''  if (!store) {
    THROW_ERR_MEMORY_ALLOCATION_FAILED(args.GetIsolate());
    return;
  }''')])
