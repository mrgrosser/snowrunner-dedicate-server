@echo off
setlocal
"%~dp0SnowRunnerClient.exe" setup --choose-launch --persistent-slot
set "result=%errorlevel%"
pause
exit /b %result%
