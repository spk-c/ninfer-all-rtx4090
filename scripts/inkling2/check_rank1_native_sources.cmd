@echo off
setlocal
if defined NINFER_RANK1_VCVARS call "%NINFER_RANK1_VCVARS%"
if errorlevel 1 exit /b 1
if defined NINFER_RANK1_EXTRA_PATH set "PATH=%NINFER_RANK1_EXTRA_PATH%;%PATH%"
if not defined NINFER_RANK1_PYTHON set "NINFER_RANK1_PYTHON=python"
"%NINFER_RANK1_PYTHON%" -u "%~dp0..\..\tools\inkling2\check_rank1_native_sources.py"
exit /b %errorlevel%
