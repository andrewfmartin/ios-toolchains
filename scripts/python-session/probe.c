#include <Python/Python.h>
#include <stdio.h>
#include <stdatomic.h>
#include <pthread.h>
#include <unistd.h>

static atomic_bool interrupt_requested;
static int checkpoint(PyObject *obj, PyFrameObject *frame, int event, PyObject *arg) {
    if (atomic_exchange(&interrupt_requested, 0)) {
        PyErr_SetNone(PyExc_KeyboardInterrupt);
        return -1;
    }
    return 0;
}
static void *interrupt(void *unused) {
    usleep(100000);
    atomic_store(&interrupt_requested, 1);
    return NULL;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.write_bytecode = config.install_signal_handlers = config.use_system_logger = 0;
    config.parse_argv = 0;
    PyStatus s = PyConfig_SetBytesString(&config, &config.home, argv[1]);
    if (!PyStatus_Exception(s)) s = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(s)) Py_ExitStatusException(s);
    PyThreadState *owner = PyEval_SaveThread();
    const char *commands[] = {
        "import sys, _imp, math, json, zlib\n"
        "print(sys.version, _imp.extension_suffixes(), math.__file__, flush=True)\n"
        "assert sys.platform=='ios' and sys.version_info[:3]==(3,15,3)\n"
        "assert any(math.__file__.endswith(s) for s in _imp.extension_suffixes())",
        "import math, json, zlib, io, contextlib, sys\n"
        "out, err = io.StringIO(), io.StringIO()\n"
        "with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):\n"
        " print('π'); print('error', file=sys.stderr)\n"
        "assert (out.getvalue(),err.getvalue())==('π\\n','error\\n')",
        "raise ValueError('expected')", "raise SystemExit(23)",
        "while True:\n x=42", "import math, json, zlib; assert math.sqrt(144)==12 and 'x' not in globals()"
    };
    for (int i=0; i<6; i++) {
        PyEval_RestoreThread(owner);
        PyObject *scope = PyDict_New();
        if (!scope) return 3;
        pthread_t worker;
        if (i==4) {
            PyEval_SetTrace(checkpoint, NULL);
            if (pthread_create(&worker,NULL,interrupt,NULL)) return 4;
        }
        PyObject *result=PyRun_String(commands[i],Py_file_input,scope,scope);
        if (i==4) {
            PyEval_SetTrace(NULL,NULL);
            pthread_join(worker,NULL);
        }
        PyObject *error=PyErr_GetRaisedException();
        int ok = result && !error;
        if (i==2 || i==4)
            ok = error && PyErr_GivenExceptionMatches(error,i==2?PyExc_ValueError:PyExc_KeyboardInterrupt);
        if (i==3 && error && PyErr_GivenExceptionMatches(error,PyExc_SystemExit)) {
            PyObject *code=PyObject_GetAttrString(error,"code");
            ok = code && PyLong_AsLong(code)==23;
            Py_XDECREF(code);
        }
        if (!ok && error) PyErr_DisplayException(error);
        Py_XDECREF(error);
        Py_XDECREF(result);
        Py_DECREF(scope);
        fprintf(stderr,"invocation %d ok=%d\n",i,ok);
        if (!ok) return 5;
        owner = PyEval_SaveThread();
    }
    PyEval_RestoreThread(owner);
    return Py_FinalizeEx()!=0;
}
