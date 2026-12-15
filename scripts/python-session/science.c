#include <Python/Python.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc != 4) return 2;
    PyConfig c;
    PyConfig_InitIsolatedConfig(&c);
    c.write_bytecode = c.install_signal_handlers = c.use_system_logger = c.parse_argv = 0;
    PyStatus s = PyConfig_SetBytesString(&c, &c.home, argv[1]);
    if (!PyStatus_Exception(s)) s = PyConfig_SetBytesString(&c, &c.executable, argv[0]);
    if (!PyStatus_Exception(s)) s = PyConfig_SetBytesArgv(&c, 2, argv+2);
    if (!PyStatus_Exception(s)) s = Py_InitializeFromConfig(&c);
    PyConfig_Clear(&c);
    if (PyStatus_Exception(s)) Py_ExitStatusException(s);
    int rc = PyRun_SimpleString(
        "import sys,runpy,platform\n"
        "print(sys.executable, sys.prefix, platform.ios_ver(), flush=True)\n"
        "assert sys.platform=='ios' and sys.version_info[:3]==(3,15,3) and __debug__\n"
        "scope=runpy.run_path(sys.argv[0])\n"
        "for i in range(2):\n"
        " scope[sys.argv[1]]()\n"
        " print('PASS',sys.argv[1],i,flush=True)\n");
    return Py_FinalizeEx() || rc;
}
