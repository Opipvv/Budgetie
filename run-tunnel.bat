@echo off
cd /d "%~dp0"
where cloudflared >nul 2>nul
if %errorlevel%==0 (
  echo Abriendo tunel publico con cloudflared...
  echo La URL https://... se mostrara abajo. Abrila en el iPhone.
  echo.
  cloudflared tunnel --url http://localhost:5000
  exit /b
)
where ngrok >nul 2>nul
if %errorlevel%==0 (
  echo Abriendo tunel publico con ngrok...
  ngrok http 5000
  exit /b
)
echo No se encontro cloudflared ni ngrok.
echo.
echo Opcion recomendada (sin instalar nada global):
echo   winget install --id Cloudflare.cloudflared
echo Luego volve a ejecutar este archivo.
echo.
echo Mientras tanto, usa la URL de red local que muestra "Gastos CLP.bat".
pause
