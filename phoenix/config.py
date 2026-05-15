"""
Phoenix 项目配置模块，用于存储全局变量
"""

from pathlib import Path

# 项目根目录路径
ROOT_PATH = Path(__file__).parent.parent

LANG_MAP = {
    "python": [
        ".py",  # Python 源文件
        ".pyw",  # Windows GUI 脚本（不弹出控制台）
        ".pyx",  # Cython 源文件
        ".pxd",  # Cython 头文件
        ".pxi",  # Cython include 文件
    ],
    "cpp": [
        ".cpp",
        ".cc",
        ".cxx",
        ".c++",
        ".cp",  # 源文件
        ".hpp",
        ".hh",
        ".hxx",
        ".h++",
        ".hp",  # 头文件
        ".h",  # 常见 C/C++ 混合头
        ".ipp",  # 内联模板文件
        ".inl",  # inline 代码
        ".m",
        ".mm",  # Objective-C / Objective-C++ 源文件
    ],
    "cuda": [
        ".cu",  # CUDA 源文件
        ".cuh",  # CUDA 头文件
    ],
}

"""
FIXME@haifeng 添加 Objective-C 支持
    "objective-c": [
        ".m",        # Objective-C 源文件
        ".mm",       # Objective-C++ 源文件
        ".h",        # 头文件
    ],
"""
