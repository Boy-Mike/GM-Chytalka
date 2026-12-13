@echo off
chcp 65001 >nul
cd /d "%~dp0"
title GM Chytalka - build EXE
if not exist ".venv\Scripts\python.exe" (
  echo  Спочатку один раз запустіть Start_GM_Chytalka.bat
  pause
  exit /b
)
echo  Збираю "GM Chytalka.exe", це займе 1-3 хвилини...
".venv\Scripts\python.exe" -m pip install pyinstaller || goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name "GM Chytalka" --icon chytalka.ico --add-data "chytalka.ico;." --add-data "assets;assets" --collect-all customtkinter --collect-data certifi chytalka.pyw || goto fail
copy /y "dist\GM Chytalka.exe" "GM Chytalka.exe" >nul
rmdir /s /q build >nul 2>nul
del /q "GM Chytalka.spec" >nul 2>nul
echo.
echo  Готово! Файл "GM Chytalka.exe" лежить у цій папці.
echo  Його можна перенести куди завгодно, наприклад на робочий стіл.
pause
exit /b
:fail
echo  Не вдалося зібрати EXE. Зробіть скріншот цього вікна.
pause
