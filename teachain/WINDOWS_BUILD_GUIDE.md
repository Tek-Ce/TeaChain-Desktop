# TeaChain Windows Desktop — Build Guide

> Build and run TeaChain as a native Windows desktop application using Visual Studio 2022.
> Compatible with **Windows 7 SP1**, Windows 8.1, Windows 10, and Windows 11.

---

## Architecture Overview

The desktop app is a **WPF shell** (C# / .NET Framework 4.8) that wraps your existing Python + React stack:

```
TeaChain.exe  (WPF + CefSharp Chromium browser)
│
├── Spawns:  teachain-backend.exe  (PyInstaller'd FastAPI on 127.0.0.1:8001)
│            ├── Serves React frontend as static files
│            └── SQLite database (teachain.db) stored next to the .exe
│
├── Displays: CefSharp ChromiumWebBrowser → http://127.0.0.1:8001
│
└── On close: Kills the backend process + shuts down Chromium
```

**Why this approach:**
- All your Python code, React code, SMS webhooks, and analytics libraries remain untouched
- A single codebase powers both the web app (server deployment) and the desktop app
- CefSharp (Chromium Embedded Framework) works on Windows 7 SP1+ unlike WebView2
- The C# shell is thin (~4 files) — all business logic stays in Python

---

## Prerequisites

Install these on your Windows development machine:

| Tool | Version | Notes |
|------|---------|-------|
| Visual Studio 2022 | 17.8+ | Community edition is free |
| .NET Framework 4.8 Targeting Pack | 4.8 | Included with VS "desktop development" workload |
| Python | 3.10+ | Must be on PATH |
| Node.js | 18+ | Must be on PATH |

**Visual Studio Workloads** (install via Visual Studio Installer):
- ".NET desktop development" — this gives you WPF, .NET Framework 4.8, and MSBuild

**End-user prerequisites** (on the machines where TeaChain will be deployed):
- .NET Framework 4.8 — pre-installed on Windows 10 May 2019 Update+. Windows 7 users download from https://go.microsoft.com/fwlink/?LinkId=2085155
- Visual C++ Redistributable 2019+ — required by CefSharp. Download from https://aka.ms/vs/17/release/vc_redist.x64.exe

---

## Project Structure

```
teachain/
├── TeaChain.Desktop.sln              ← Open this in Visual Studio
├── TeaChain.Desktop/
│   ├── TeaChain.Desktop.csproj       ← .NET Framework 4.8 WPF + CefSharp
│   ├── App.xaml / App.xaml.cs        ← CefSharp initialisation + cleanup
│   ├── MainWindow.xaml / .cs         ← Splash screen → ChromiumWebBrowser → error overlay
│   ├── BackendProcessManager.cs      ← Spawns/polls/kills the Python backend
│   ├── Properties/
│   │   └── launchSettings.json       ← Debug config (TEACHAIN_DEV=1)
│   └── Assets/
│       └── teachain.ico              ← App icon
│
├── teachain_backend.py               ← PyInstaller entry point (same level as app/)
├── requirements.txt                  ← Python dependencies
│
├── app/                              ← FastAPI backend (your existing code)
│   ├── main.py
│   ├── database.py                   ← Updated: SQLite + PostgreSQL dual support
│   ├── models/
│   ├── services/
│   └── api/v1/routes/
│
├── frontend/                         ← React frontend (your existing code)
│   ├── src/
│   ├── dist/                         ← Built output (npm run build)
│   ├── vite.config.js                ← Updated: base './' for static serving
│   └── package.json
│
├── build.cmd                         ← One-click build script
├── .env.desktop                      ← Desktop-mode environment variables
└── .gitignore
```

---

## Building — Step by Step

### Step 1: Open the solution in Visual Studio

Double-click `TeaChain.Desktop.sln`. Visual Studio will:
- Load the project
- Detect the NuGet packages (CefSharp.Wpf, Newtonsoft.Json)
- Prompt you to restore — click **Restore**

The first NuGet restore downloads ~80 MB (CefSharp includes the full Chromium engine).

### Step 2: Build the React frontend

Open a terminal in the project root:

```cmd
cd frontend
npm install
npm run build
```

This creates `frontend\dist\` with `index.html` and `assets/`.

### Step 3: Build the Python backend .exe

From the **project root** (where `teachain_backend.py` and `app/` both live):

```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pyinstaller aiosqlite python-multipart

pyinstaller teachain_backend.py ^
    --onefile ^
    --name teachain-backend ^
    --hidden-import aiosqlite ^
    --hidden-import sqlalchemy.dialects.sqlite ^
    --hidden-import sqlalchemy.dialects.sqlite.aiosqlite ^
    --hidden-import python_multipart ^
    --add-data "frontend/dist;frontend_dist" ^
    --noconfirm
```

This produces `dist\teachain-backend.exe`.

### Step 4: Build the WPF shell

In Visual Studio: **Build → Build Solution** (Ctrl+Shift+B)

Or from command line:
```cmd
dotnet build TeaChain.Desktop.sln -c Release
```

### Step 5: Copy backend .exe for debugging

Copy `dist\teachain-backend.exe` into the WPF build output folder:

```cmd
copy dist\teachain-backend.exe TeaChain.Desktop\bin\x64\Release\net48\
```

### Step 6: Run

Press **F5** in Visual Studio, or double-click `TeaChain.exe` in the output folder.

The app will:
1. Show a green splash screen ("Initialising...")
2. Start `teachain-backend.exe` as a background process
3. Poll `http://127.0.0.1:8001/api/v1/health` until the server responds
4. Load the React frontend in the CefSharp Chromium browser
5. Transition from splash to the full app

---

## One-Click Build

Instead of doing each step manually:

```cmd
build.cmd
```

This builds everything and assembles a ready-to-distribute folder at `release\TeaChain\`.

---

## Development Workflow

### Frontend-only changes

1. Start the Vite dev server: `cd frontend && npm run dev`
2. Start the Python backend: `copy .env.desktop .env && python teachain_backend.py`
3. In Visual Studio, press F5 — the WPF shell detects `TEACHAIN_DEV=1` (from launchSettings.json) and connects to `http://localhost:3000` (Vite hot-reload) instead of the backend's static files

### Backend-only changes

1. Edit Python code
2. Test with: `uvicorn app.main:app --reload --port 8001`
3. When satisfied, rebuild the .exe with PyInstaller

### C# shell changes

1. Edit in Visual Studio, press F5 to build and debug
2. The shell is thin (~4 files) so changes are infrequent

---

## How It Works — Key Components

### App.xaml.cs — CefSharp Initialisation

CefSharp must be initialised **once** before any browser control is created. `App.xaml.cs` does this in `OnStartup()`:
- Sets cache directory to `%LocalAppData%\TeaChain\CefCache`
- Disables CefSharp logging in production
- On exit: calls `BackendProcessManager.Shutdown()` then `Cef.Shutdown()`

### BackendProcessManager.cs

Singleton that handles the Python backend:
- **FindBackendExe()** — searches for `teachain-backend.exe` in the same directory, `resources\`, and `dist\`
- **StartAndWaitAsync()** — starts the process, polls health every 500ms for up to 45 seconds
- **Shutdown()** — uses `taskkill /T /F /PID` to kill the entire process tree (the .NET Framework way — `.Kill(entireProcessTree: true)` is .NET Core only)
- **Reset()** — clears the shutdown flag so retry works

### MainWindow.xaml.cs

Three visual layers:
1. **CefSharp ChromiumWebBrowser** — your React app
2. **SplashOverlay** — green loading screen during startup
3. **ErrorOverlay** — error message with Retry and Exit buttons

External links (target="_blank") are intercepted by `ExternalLinkHandler` and opened in the user's default browser.

### teachain_backend.py

PyInstaller entry point:
1. Detects whether it's running as a compiled .exe or in development
2. Sets `DATABASE_URL` to SQLite (file next to the .exe)
3. Creates all database tables via `Base.metadata.create_all`
4. Mounts `frontend/dist/` as FastAPI static files
5. Adds a catch-all route serving `index.html` for SPA client-side routing
6. Starts uvicorn on `127.0.0.1:8001` (single worker for SQLite)

### database.py (modified)

Now detects whether the DATABASE_URL is SQLite or PostgreSQL and configures the engine accordingly:
- SQLite: `check_same_thread=False`, no pool_pre_ping
- PostgreSQL: `pool_pre_ping=True` (server mode)

---

## Packaging for Distribution

### Option A: Folder distribution (simplest)

After `build.cmd`, zip the `release\TeaChain\` folder. Users extract and run `TeaChain.exe`.

**Important:** The CefSharp Chromium files (`locales\`, `swiftshader\`, `CefSharp.*.dll`, `libcef.dll`) must be in the same folder as `TeaChain.exe`. Don't reorganise the folder structure.

### Option B: Inno Setup installer (recommended)

Create an Inno Setup `.iss` script that:
1. Installs to `C:\Program Files\TeaChain\`
2. Creates Start Menu and Desktop shortcuts
3. Bundles the VC++ Redistributable installer (for Windows 7 machines)
4. Checks for .NET Framework 4.8 and prompts to install if missing
5. Registers an uninstaller

### Option C: WiX / MSI

Use the WiX Toolset to create a proper Windows Installer (.msi) package. More complex to set up but integrates with enterprise deployment tools (SCCM, GPO).

---

## Distribution Sizes

| Component | Size |
|-----------|------|
| TeaChain.exe (WPF shell) | ~1 MB |
| CefSharp + Chromium DLLs | ~180 MB |
| teachain-backend.exe | ~80-120 MB |
| **Total distribution** | **~260-300 MB** |

**Note:** CefSharp is large because it includes the full Chromium rendering engine. This is the trade-off for Windows 7 support. If you later drop Windows 7 support, you can switch to WebView2 (which uses the system-installed Edge Chromium and adds ~0 MB to your distribution).

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "Cannot find teachain-backend.exe" | Copy it to the same folder as `TeaChain.exe` |
| Backend times out (45s) | Run `teachain-backend.exe` from a command prompt to see Python errors |
| Blank white screen in CefSharp | Press F12 (if dev tools enabled) to check console errors |
| CefSharp crash on startup | Install VC++ Redistributable 2019: https://aka.ms/vs/17/release/vc_redist.x64.exe |
| "Could not load file CefSharp.Core.dll" | Make sure all CefSharp DLLs and the `locales/` folder are present |
| Win7: ".NET Framework 4.8 required" | Download from https://go.microsoft.com/fwlink/?LinkId=2085155 |
| SQLite "database is locked" | Only one instance of TeaChain should run at a time |
| NuGet restore fails | Open VS → Tools → NuGet Package Manager → Manage Packages for Solution → Restore |
| PyInstaller "ModuleNotFoundError" | Add `--hidden-import module_name` to the PyInstaller command |

---

## CefSharp vs WebView2 — Quick Reference

| Feature | CefSharp (current) | WebView2 (future option) |
|---------|-------------------|--------------------------|
| Min OS | Windows 7 SP1 | Windows 10 1607+ |
| Distribution size | +180 MB (bundled) | +0 MB (uses system Edge) |
| NuGet package | `CefSharp.Wpf` | `Microsoft.Web.WebView2` |
| Chromium updates | Manual (NuGet update) | Automatic (Edge updates) |
| .NET Framework | 4.6.2+ | 4.6.2+ |
| .NET (Core) | 6.0+ | 6.0+ |

If you later decide to drop Windows 7 support, switching from CefSharp to WebView2 requires changing ~20 lines of C# code (the XAML and backend stay identical).

---

*TeaChain v1.0 — InnoSpatium Co. © 2026*
