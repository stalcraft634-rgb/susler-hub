@echo off
chcp 65001 >nul
cd /d "D:\HUB"

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

python -m PyInstaller --noconfirm --onedir --windowed --clean --noupx ^
  --icon="hub_icon.ico" ^
  --collect-all="customtkinter" ^
  --collect-all="cv2" ^
  --collect-all="PIL" ^
  --hidden-import="cv2" ^
  --hidden-import="numpy" ^
  --hidden-import="PIL._tkinter_finder" ^
  --name="susler_hub" ^
  "susler_hub.py"

if errorlevel 1 (
    echo [ERROR] PyInstaller failed.
    pause
    exit /b 1
)

set "OUT_DIR=dist\susler_hub"

for %%F in (
    "apps.json"
    "hub_icon.ico"
    "icon.ico"
    "voices of the void.jpg"
    "1213.mp4"
    "LOL.mp4"
    "SECRET.mp4"
    "steam_achievement.mp3"
    "(Official) Tower Defense Simulator OST - A Violent Night.mp3"
) do (
    if exist "%%~F" (
        copy /y "%%~F" "%OUT_DIR%\" >nul
        echo [COPY] %%~F
    ) else (
        echo [MISS] %%~F
    )
)

for %%D in ("apps" "assets" "creators" "achievements") do (
    if exist "%%~D" (
        robocopy "%%~D" "%OUT_DIR%\%%~D" /E /NFL /NDL /NJH /NJS >nul
        echo [DIR]  %%~D
    ) else (
        echo [NODIR] %%~D
    )
)

if not exist "%OUT_DIR%\achievements" mkdir "%OUT_DIR%\achievements" >nul

echo [DONE] Build and resources synced to %OUT_DIR%
pause