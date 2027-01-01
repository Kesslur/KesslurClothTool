@echo off
cd /d "%~dp0"
set "KESSLUR_NATIVE_SDK=dotnet"
if exist "%~dp0build\dotnet-sdk\dotnet.exe" set "KESSLUR_NATIVE_SDK=%~dp0build\dotnet-sdk\dotnet.exe"
"%KESSLUR_NATIVE_SDK%" publish tools\native\Native.csproj -c Release -r win-x64 --self-contained true -p:NuGetAudit=false --ignore-failed-sources -o tools\native\bin
if errorlevel 1 goto failed
python tools\build_frontend.py
if errorlevel 1 goto failed
python server.py %*
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
