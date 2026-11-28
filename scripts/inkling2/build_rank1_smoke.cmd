@echo off
setlocal
if defined NINFER_RANK1_VCVARS call "%NINFER_RANK1_VCVARS%"
if errorlevel 1 exit /b 1
if defined NINFER_RANK1_EXTRA_PATH set "PATH=%NINFER_RANK1_EXTRA_PATH%;%PATH%"
cd /d "%~dp0..\.." || exit /b 1
nvcc -arch=sm_89 -std=c++17 -O2 tests\models\inkling2\rank1_adapter_smoke.cu -o rank1_adapter_smoke.exe
if errorlevel 1 exit /b 1
rank1_adapter_smoke.exe
exit /b %errorlevel%
