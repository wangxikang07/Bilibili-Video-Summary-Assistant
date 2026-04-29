"""
B站视频总结助手 - PyInstaller 打包脚本
运行方式: python build.py

自动处理 TCL/TK 路径问题，解决 "Failed to execute script pyi_rth_tkinter" 错误。
"""

import os
import sys
import shutil
import subprocess


def find_tcl_tk():
    """自动查找 Python 安装目录下的 tcl/tk 路径"""
    prefix = sys.prefix
    tcl_base = os.path.join(prefix, "tcl")

    tcl_dir = tk_dir = None
    if os.path.exists(tcl_base):
        for item in os.listdir(tcl_base):
            full = os.path.join(tcl_base, item)
            if item.startswith("tcl") and os.path.isdir(full):
                tcl_dir = full
            elif item.startswith("tk") and os.path.isdir(full):
                tk_dir = full

    return tcl_dir, tk_dir


def main():
    # 清理上次构建
    for d in ["build", "dist"]:
        if os.path.exists(d):
            shutil.rmtree(d)
    for f in ["B站视频总结助手.spec"]:
        if os.path.exists(f):
            os.remove(f)

    # 查找 tcl/tk 路径
    tcl_dir, tk_dir = find_tcl_tk()
    print(f"Python 安装目录: {sys.prefix}")
    print(f"找到 TCL 目录: {tcl_dir}")
    print(f"找到 TK 目录: {tk_dir}")

    # 确保 PyInstaller 已安装
    try:
        import PyInstaller
        print(f"PyInstaller 版本: {PyInstaller.__version__}")
    except ImportError:
        print("正在安装 PyInstaller...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "pyinstaller"],
            check=True,
        )
        print()

    # 构建参数列表（用列表避免引号转义问题）
    # 使用 sys.executable -m PyInstaller 确保用当前 Python 的 PyInstaller
    args = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name=B站视频总结助手",
        "--clean",
        # tkinter 隐藏导入（解决 pyi_rth_tkinter 报错）
        "--hidden-import=tkinter",
        "--hidden-import=_tkinter",
        "--hidden-import=tkinter.scrolledtext",
        "--hidden-import=tkinter.filedialog",
        "--hidden-import=tkinter.messagebox",
        "--hidden-import=tkinter.simpledialog",
        # 收集 tkinter 的所有数据和依赖（包括 TCL/TK 库文件）
        "--collect-data", "tkinter",
        "--collect-data", "_tkinter",
        "--collect-submodules", "tkinter",
        # 收集 tcl/tk 二进制文件
        "--collect-binaries", "_tkinter",
        # B站 API 模块
        "--hidden-import=requests",
        # 配置文件
        "--add-data=api.txt;.",
    ]

    args.append("main.py")

    print("执行打包命令...")
    print(f"{sys.executable} -m PyInstaller {' '.join(args[3:])}")
    print()

    # 设置正确的环境变量（覆盖可能错误的环境变量）
    env = os.environ.copy()
    if tcl_dir:
        env["TCL_LIBRARY"] = tcl_dir
    if tk_dir:
        env["TK_LIBRARY"] = tk_dir

    result = subprocess.run(args, env=env)
    if result.returncode == 0:
        print()
        print("=" * 50)
        print("打包成功！")
        print(f"EXE 文件: {os.path.abspath('dist/B站视频总结助手.exe')}")
        print("=" * 50)
    else:
        print()
        print(f"打包失败，退出码: {result.returncode}")
        sys.exit(1)


if __name__ == "__main__":
    main()
