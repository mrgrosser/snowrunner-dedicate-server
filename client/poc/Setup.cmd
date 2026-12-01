@echo off
setlocal
"%~dp0SnowRunnerClient.exe" setup
set "result=%errorlevel%"
pause
exit /b %result%
