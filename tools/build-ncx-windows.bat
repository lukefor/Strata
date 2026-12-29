@echo off
setlocal
rem Builds the NemoChonk pack engine (ncx, loads .strata files) on Windows.
rem Save as tools\build-ncx-windows.bat in the Strata checkout.
rem Needs: VS 2022 Build Tools (C++), CUDA toolkit, CMake, Ninja.
rem NC_CUDA_ARCH: 75 (default, RTX 20xx), 86, 89, 120a, or all.

pushd "%~dp0.." || exit /b 1

if not defined NC_CUDA_ARCH set "NC_CUDA_ARCH=75"
set "ARCHS=%NC_CUDA_ARCH%"
if /i "%NC_CUDA_ARCH%"=="all" set "ARCHS=75;80;86;89;90;120a"

if "%CUDA_PATH%"=="" for /d %%C in ("%ProgramFiles%\NVIDIA GPU Computing Toolkit\CUDA\v*") do set "CUDA_PATH=%%~fC"
if not exist "%CUDA_PATH%\bin\nvcc.exe" ( echo CUDA toolkit not found - set CUDA_PATH & exit /b 1 )
set "PATH=%CUDA_PATH%\bin;%PATH%"

if defined VSCMD_VER goto have_msvc
set "VSDIR="
set "VSINST=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer"
if not exist "%VSINST%\vswhere.exe" goto no_msvc
pushd "%VSINST%"
for /f "usebackq delims=" %%i in (`.\vswhere.exe -latest -products * -version "[17.0,18.0)" -property installationPath`) do set "VSDIR=%%i"
popd
if not defined VSDIR goto no_msvc
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul || goto no_msvc

:have_msvc
rem CUDA headers need the standard MSVC preprocessor; CL reaches cl.exe even via nvcc.
set "CL=/Zc:preprocessor %CL%"
if not defined CUDA_PATH goto no_cuda
where cmake >nul 2>&1 || goto no_tools
where ninja >nul 2>&1 || goto no_tools

echo Building ncx for sm_%ARCHS% ...
cmake -G Ninja -S engine\src\nemochonk -B build-ncx -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES="%ARCHS%" || goto fail
cmake --build build-ncx --target ncx || goto fail

set "EXE="
for /f "delims=" %%f in ('dir /b /s build-ncx\ncx.exe 2^>nul') do set "EXE=%%f"
if not defined EXE goto no_exe

if not exist build-ncx\dist mkdir build-ncx\dist
copy /y "%EXE%" build-ncx\dist\strata-nemochonk.exe >nul || goto fail
for %%f in ("%CUDA_PATH%\bin\cudart64_*.dll" "%CUDA_PATH%\bin\cublas*64_*.dll" "%CUDA_PATH%\bin\x64\cudart64_*.dll" "%CUDA_PATH%\bin\x64\cublas*64_*.dll") do copy /y "%%f" build-ncx\dist\ >nul

build-ncx\dist\strata-nemochonk.exe --version || goto fail
echo.
echo Done: %CD%\build-ncx\dist\strata-nemochonk.exe
popd
exit /b 0

:no_msvc
echo ERROR: Visual Studio 2022 C++ build tools not found.
goto fail
:no_cuda
echo ERROR: CUDA_PATH is not set. Install the CUDA toolkit and open a new terminal.
goto fail
:no_tools
echo ERROR: cmake or ninja is not on PATH.
goto fail
:no_exe
echo ERROR: the build finished but ncx.exe was not found under build-ncx.
:fail
echo Build failed.
popd
exit /b 1
