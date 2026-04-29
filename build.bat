@echo off
chcp 65001 >nul
echo ========================================
echo    B站视频总结助手 - 打包脚本
echo ========================================
echo.

REM 使用当前 PATH 中的 Python
set PYTHON=python

REM 清除错误的 TCL/TK 环境变量（防止打包报错）
set TCL_LIBRARY=
set TK_LIBRARY=

echo 使用的 Python:
%PYTHON% --version
echo.

REM 确保 PyInstaller 已安装
%PYTHON% -m pip install pyinstaller -q

echo 开始打包...
%PYTHON% -m PyInstaller --onefile --windowed ^
    --name="B站视频总结助手" ^
    --clean ^
    --hidden-import=tkinter --hidden-import=_tkinter ^
    --hidden-import=tkinter.scrolledtext ^
    --hidden-import=tkinter.filedialog ^
    --hidden-import=tkinter.messagebox ^
    --hidden-import=tkinter.simpledialog ^
    --collect-data tkinter --collect-data _tkinter ^
    --collect-submodules tkinter ^
    --collect-binaries _tkinter ^
    --hidden-import=requests ^
    --add-data="api.txt;." ^
    main.py

echo.
if %ERRORLEVEL% equ 0 (
    echo ========================================
    echo 打包成功！
    echo EXE 文件: dist\B站视频总结助手.exe
    echo ========================================
) else (
    echo 打包失败，错误码: %ERRORLEVEL%
)

pause
