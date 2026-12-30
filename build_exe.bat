@echo off
rem 今日事 · 待办板 一键打包（Windows）
rem 前置：已安装 Python 3.10+，并 pip install pyinstaller
setlocal
cd /d %~dp0
python -m PyInstaller --noconfirm today-todo.spec
if errorlevel 1 (
  echo 打包失败，请检查上方报错。
  pause
  exit /b 1
)
echo.
echo 打包完成：dist\今日事.exe
pause
