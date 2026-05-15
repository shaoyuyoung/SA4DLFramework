from .filer import rm_dir


def phoenix_rm_operation():
    """
    删除所有可保留文件及其目录
    """
    rm_dir("results")
    rm_dir("output")


if __name__ == "__main__":
    phoenix_rm_operation()
