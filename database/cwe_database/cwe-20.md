## CWE ID
CWE-20


## CWE name
Improper Input Validation


## CWE description
The product receives input or state that is not validated correctly before use. In a DL framework, this can map to tensor shape, dtype, device, stride, index, size, layout, or serialization metadata reaching C++/CUDA kernels, dispatch logic, memory allocation, or cross-language bindings without adequate validation.
