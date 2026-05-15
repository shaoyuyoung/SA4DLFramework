## CWE ID
CWE-94


## CWE name
Improper Control of Generation of Code ('Code Injection')


## CWE description
The product constructs or executes code from externally influenced input without sufficient control. In a DL framework, this can map to generated kernels, JIT/compiler paths, Python/C++ extension loading, model graph lowering, or dynamic operator registration paths that accept untrusted code, expressions, filenames, or compilation options.
