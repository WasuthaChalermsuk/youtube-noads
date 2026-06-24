@echo off
cd /d "C:\Users\zeeso\scripts\youtube-noads"

echo Starting No Ads YouTube server...
start /B python app.py > server.log 2>&1

timeout /t 3 /nobreak > nul

echo Starting ngrok tunnel...
start /B "ngrok" "C:\Users\zeeso\scripts\ngrok\ngrok.exe" http 8765 > "C:\Users\zeeso\scripts\ngrok\ngrok_tunnel.log" 2>&1

timeout /t 5 /nobreak > nul

echo.
echo ========================================
echo   URL: https://mortuary-multiple-aluminum.ngrok-free.dev
echo   เปลี่ยนจากมือถือได้เลย!
echo ========================================
echo.
pause
