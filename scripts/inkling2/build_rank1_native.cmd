@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
if defined NINFER_RANK1_VCVARS call "%NINFER_RANK1_VCVARS%"
if errorlevel 1 exit /b 1
if defined NINFER_RANK1_EXTRA_PATH set "PATH=%NINFER_RANK1_EXTRA_PATH%;%PATH%"
if not exist atomicchat-adapter mkdir atomicchat-adapter
if not defined NINFER_RANK1_PYTHON set "NINFER_RANK1_PYTHON=python"
if not defined NINFER_MEDIA_SOURCES_DIR exit /b 2
if not defined NINFER_VCPKG_TREE exit /b 2
cmake -S . -B build-rank1-sm89 -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 "-DNINFER_MEDIA_SOURCES_DIR=%NINFER_MEDIA_SOURCES_DIR%" "-DNINFER_VCPKG_TREE=%NINFER_VCPKG_TREE%" -DBUILD_TESTING=OFF -DNINFER_BUILD_BENCHMARKS=OFF -DNINFER_SHARED_RUNTIME=OFF "-DPython3_EXECUTABLE=%NINFER_RANK1_PYTHON%" > atomicchat-adapter\native-configure.log 2>&1
if errorlevel 1 exit /b 1
ninja -C build-rank1-sm89 -t targets all > atomicchat-adapter\native-targets.log
if errorlevel 1 exit /b 1
cmake --build build-rank1-sm89 --target ninfer-serve ninfer --parallel 10 > atomicchat-adapter\native-build.log 2>&1
exit /b %errorlevel%
