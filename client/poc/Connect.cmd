@echo off
setlocal
"%~dp0SnowRunnerClient.exe" connect
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
