@echo off
REM ============================================================================
REM  TeaChain Windows Desktop — Full Build Script
REM  Run this from the project root (where TeaChain.Desktop.sln is)
REM
REM  Prerequisites:
REM    1. Python 3.10+ installed and on PATH
REM    2. Node.js 18+ installed and on PATH
REM    3. Visual Studio 2022 with ".NET desktop development" workload
REM       (includes .NET Framework 4.8 targeting pack and MSBuild)
REM
REM  Target OS: Windows 7 SP1, Windows 8.1, Windows 10, Windows 11
REM
REM  This script will:
REM    Step 1: Build the React frontend (npm run build)
REM    Step 2: Build the Python backend into a single .exe (PyInstaller)
REM    Step 3: Build the C# WPF shell (dotnet build / msbuild)
REM    Step 4: Copy all artifacts into a release folder
REM ============================================================================

setlocal enabledelayedexpansion

set "ROOT=%~dp0"
set "RELEASE_DIR=%ROOT%release\TeaChain"

echo.
echo  =========================================================
echo     TeaChain Desktop Build Script
echo     InnoSpatium Co. (c) 2026
echo     Target: .NET Framework 4.8 + CefSharp (Win7 SP1+)
echo  =========================================================
echo.

REM ─── Step 1: Build React Frontend ──────────────────────────────────────────
echo [1/4] Building React frontend...
cd /d "%ROOT%frontend"

if not exist "node_modules" (
    echo      Installing npm dependencies...
    call npm install
    if errorlevel 1 (
        echo ERROR: npm install failed.
        exit /b 1
    )
)

call npm run build
if errorlevel 1 (
    echo ERROR: Frontend build failed.
    exit /b 1
)
echo      Done: Frontend built to frontend\dist\
echo.

REM ─── Step 2: Build Python Backend ─────────────────────────────────────────
echo [2/4] Building Python backend with PyInstaller...
cd /d "%ROOT%"

REM Create or reuse virtual environment
if not exist ".venv" (
    echo      Creating Python virtual environment...
    python -m venv .venv
)

echo      Installing Python dependencies...
call .venv\Scripts\pip install -r requirements.txt -q
call .venv\Scripts\pip install pyinstaller aiosqlite python-multipart -q

echo      Running PyInstaller (from project root so app/ is importable)...
call .venv\Scripts\pyinstaller teachain_backend.py ^
    --onefile ^
    --name teachain-backend ^
    --hidden-import aiosqlite ^
    --hidden-import sqlalchemy.dialects.sqlite ^
    --hidden-import sqlalchemy.dialects.sqlite.aiosqlite ^
    --hidden-import python_multipart ^
    --add-data "frontend/dist;frontend_dist" ^
    --noconfirm ^
    --clean

if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    exit /b 1
)
echo      Done: Backend built to dist\teachain-backend.exe
echo.

REM ─── Step 3: Build C# WPF Shell ───────────────────────────────────────────
echo [3/4] Building WPF desktop shell (.NET Framework 4.8)...
cd /d "%ROOT%"

REM Restore NuGet packages first (CefSharp is large ~80MB download)
echo      Restoring NuGet packages (CefSharp + Newtonsoft.Json)...
dotnet restore TeaChain.Desktop.sln
if errorlevel 1 (
    echo      dotnet restore failed. Trying nuget.exe...
    nuget restore TeaChain.Desktop.sln 2>nul
)

REM Build
dotnet build TeaChain.Desktop.sln -c Release
if errorlevel 1 (
    echo.
    echo      dotnet build failed. Trying MSBuild directly...
    REM Try MSBuild from VS 2022 install
    set "MSBUILD="
    if exist "C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe" (
        set "MSBUILD=C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe"
    )
    if exist "C:\Program Files\Microsoft Visual Studio\2022\Professional\MSBuild\Current\Bin\MSBuild.exe" (
        set "MSBUILD=C:\Program Files\Microsoft Visual Studio\2022\Professional\MSBuild\Current\Bin\MSBuild.exe"
    )
    if exist "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\MSBuild\Current\Bin\MSBuild.exe" (
        set "MSBUILD=C:\Program Files\Microsoft Visual Studio\2022\Enterprise\MSBuild\Current\Bin\MSBuild.exe"
    )
    if defined MSBUILD (
        "!MSBUILD!" TeaChain.Desktop.sln /p:Configuration=Release /restore
    ) else (
        echo ERROR: Could not find MSBuild.
        echo TIP: Open TeaChain.Desktop.sln in Visual Studio and build from there.
        exit /b 1
    )
)
echo      Done: WPF shell built
echo.

REM ─── Step 4: Assemble Release ─────────────────────────────────────────────
echo [4/4] Assembling release package...

if exist "%RELEASE_DIR%" rmdir /s /q "%RELEASE_DIR%"
mkdir "%RELEASE_DIR%"

REM Copy WPF output (.NET Framework 4.8 output folder)
REM CefSharp needs the locales/ and swiftshader/ folders too
set "BUILD_OUT="
if exist "%ROOT%TeaChain.Desktop\bin\x64\Release\net48\win-x64" (
    set "BUILD_OUT=%ROOT%TeaChain.Desktop\bin\x64\Release\net48\win-x64"
) else if exist "%ROOT%TeaChain.Desktop\bin\Release\net48\win-x64" (
    set "BUILD_OUT=%ROOT%TeaChain.Desktop\bin\Release\net48\win-x64"
) else if exist "%ROOT%TeaChain.Desktop\bin\x64\Release\net48" (
    set "BUILD_OUT=%ROOT%TeaChain.Desktop\bin\x64\Release\net48"
) else if exist "%ROOT%TeaChain.Desktop\bin\Release\net48" (
    set "BUILD_OUT=%ROOT%TeaChain.Desktop\bin\Release\net48"
)

if defined BUILD_OUT (
    xcopy /s /y "!BUILD_OUT!\*" "%RELEASE_DIR%\" >nul
) else (
    echo WARNING: Could not find build output folder.
    echo          Check TeaChain.Desktop\bin\ for the correct path.
    dir /s /ad "%ROOT%TeaChain.Desktop\bin\" 2>nul
)

REM Copy backend exe alongside TeaChain.exe (same folder so BackendProcessManager finds it)
copy /y "%ROOT%dist\teachain-backend.exe" "%RELEASE_DIR%\" >nul

echo.
echo  =========================================================
echo               BUILD COMPLETE!
echo  =========================================================
echo.
echo  Output: %RELEASE_DIR%\
echo.
echo  Contents:
echo    TeaChain.exe           -- WPF desktop shell
echo    teachain-backend.exe   -- FastAPI backend (SQLite)
echo    CefSharp.*.dll         -- Chromium browser engine
echo    locales\               -- Chromium locale files
echo.
echo  Supported OS: Windows 7 SP1, 8.1, 10, 11
echo.
echo  End-user prerequisites:
echo    - .NET Framework 4.8 (pre-installed on Windows 10+)
echo    - Windows 7 users: download from
echo      https://go.microsoft.com/fwlink/?LinkId=2085155
echo    - Visual C++ Redistributable 2019 (for CefSharp)
echo      https://aka.ms/vs/17/release/vc_redist.x64.exe
echo.
echo  To run: double-click TeaChain.exe
echo.

pause
