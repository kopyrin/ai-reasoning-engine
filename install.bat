@echo off
cd /d "%~dp0"
call start.bat --install
exit /b %ERRORLEVEL%