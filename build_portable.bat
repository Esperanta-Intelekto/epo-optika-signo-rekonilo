@echo off
REM ============================================================
REM  构建 epo-optika-signo-rekognilo 免安装便携版
REM  前提：本机已装 Python 3.x（含 tkinter）。本脚本会自动安装 PyInstaller。
REM  产物：dist\epo-optika-signo-rekognilo\epo-optika-signo-rekognilo.exe（整个 epo-optika-signo-rekognilo 文件夹拷走即可运行）
REM ============================================================
cd /d "%~dp0"

echo [1/3] 检查/安装 PyInstaller ...
python -m pip install --disable-pip-version-check pyinstaller >nul 2>&1
if errorlevel 1 (
    echo PyInstaller 安装失败，请手动执行: python -m pip install pyinstaller
    pause
    exit /b 1
)

echo [2/3] 开始打包（可能需要 1-3 分钟）...
python -m PyInstaller --noconfirm --clean --windowed --name epo-optika-signo-rekognilo --icon=app.ico --add-data "app.ico;." ^
    --collect-submodules app ^
    --hidden-import tkinter ^
    --hidden-import tkinter.scrolledtext ^
    --collect-all PIL ^
    main.py
if errorlevel 1 (
    echo 打包失败，请查看上方报错。
    pause
    exit /b 1
)

echo [3/3] 完成。
echo.
echo   产物目录: dist\epo-optika-signo-rekognilo\
echo   启动程序: dist\epo-optika-signo-rekognilo\epo-optika-signo-rekognilo.exe
echo   把整个 epo-optika-signo-rekognilo 文件夹复制到任意 Windows 10+ 机器即可直接运行，无需安装。
echo.
pause
