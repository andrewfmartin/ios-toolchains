"""Bind the scoped observer to the pinned command before compiling either slice."""
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
if hashlib.sha256(path.read_bytes()).hexdigest() != 'f790cab0cfe5f0404d0b8719772b3ec6c7ede400edbc308b9685b188d66c74eb':
    raise ValueError("command source drift")
text = path.read_text()
for old, new in [
    ('#include "node.h"', '#include "node.h"\n#include "heap.inc"'),
    ('      auto loaded = node::LoadEnvironment(', '''      node_memory::CommandHeap heap(isolate);
      if (heap.allowed()) {
      auto loaded = node::LoadEnvironment('''),
    ('        if (!requested_exit) rc = loop_rc;\n      }', '''        if (!requested_exit) rc = loop_rc;
      }
      }
      if (!heap.finish()) rc = 1;''')]:
    if text.count(old) != 1:
        raise ValueError(old)
    text = text.replace(old, new)
path.write_text(text)
