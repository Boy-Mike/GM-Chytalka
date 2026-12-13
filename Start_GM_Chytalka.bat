@echo off
chcp 65001 >nul
cd /d "%~dp0"
title GM Chytalka

rem --- already installed: open the app without a console window
if exist ".venv\Scripts\pythonw.exe" if exist ".venv\Lib\site-packages\customtkinter" (
  start "" ".venv\Scripts\pythonw.exe" "%~dp0chytalka.pyw"
  exit /b
)

rem --- first run: open the GM installer
py -3 -c "import tkinter" >nul 2>nul && goto use_py
python -c "import tkinter" >nul 2>nul && goto use_python
goto no_python

:use_py
start "" pyw -3 "%~dp0Setup_GM_Chytalka.pyw"
exit /b

:use_python
start "" pythonw "%~dp0Setup_GM_Chytalka.pyw"
exit /b

:no_python
echo.
echo  ===  GM Читалка  ===
echo  Для роботи потрібен Python. Встановлюю Python 3.12...
echo.
winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
echo.
echo  Готово. ЗАКРИЙТЕ це вікно і ще раз запустіть Start_GM_Chytalka.bat
echo  Якщо не вийшло: встановіть Python з https://www.python.org/downloads/
echo  і поставте галочку "Add python.exe to PATH".
pause
