@echo off
echo Installing PyInstaller (jodi na thake)...
pip install pyinstaller
echo Building EXE...
pyinstaller --noconfirm --onefile --windowed --add-binary "ffmpeg.exe;." --icon icon.ico --name RB_Rakib_Streamer fb_direct_live_streamer.py
echo.
echo Done! EXE: dist\RB_Rakib_Streamer.exe
echo Note: ffmpeg.exe ei folder e thakle EXE er vitore bundle hobe; na thakle ffmpeg alada install thakte hobe (https://ffmpeg.org/download.html)
pause
