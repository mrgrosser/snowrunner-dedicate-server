@echo off
setlocal
"%~dp0SnowRunnerClient.exe" setup --choose-launch
set "result=%errorlevel%"
pause
exit /b %result%
