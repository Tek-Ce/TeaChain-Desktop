; ============================================================================
;  TeaChain Desktop — Inno Setup Installer Script
;  Produces a single TeaChain-Setup.exe installer
;
;  Prerequisites on the build machine:
;    - Inno Setup 6.x  (https://jrsoftware.org/isinfo.php)
;    - Already built:
;        TeaChain.Desktop\bin\Release\net48\win-x64\   (dotnet build)
;        dist\teachain-backend.exe                      (PyInstaller)
;    - Optional: ngrok.exe in the project root (bundled for SMS support)
;
;  Build:
;    iscc installer.iss
;  or open installer.iss in Inno Setup IDE and press Compile (F9)
; ============================================================================

#define MyAppName      "TeaChain"
#define MyAppVersion   "1.0.0"
#define MyAppPublisher "InnoSpatium Co."
#define MyAppExeName   "TeaChain.exe"
#define BuildOut       "TeaChain.Desktop\bin\Release\net48\win-x64"

[Setup]
AppId={{A3F2C1D4-8B7E-4F6A-9C2D-1E5B3A4F7D8C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://innospatium.co.ke
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=installer_output
OutputBaseFilename=TeaChain-Setup-v{#MyAppVersion}
SetupIconFile={#BuildOut}\Assets\teachain.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; Minimum: Windows 7 SP1
MinVersion=6.1sp1
; Require 64-bit Windows (CefSharp x64)
ArchitecturesRequired=x64
ArchitecturesInstallIn64BitMode=x64
; Show a license / readme page
; LicenseFile=LICENSE.txt
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
; ── WPF shell + CefSharp Chromium engine ────────────────────────────────────
Source: "{#BuildOut}\*"; \
    DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

; ── Python FastAPI backend (PyInstaller bundle) ──────────────────────────────
Source: "dist\teachain-backend.exe"; \
    DestDir: "{app}"; \
    Flags: ignoreversion

; ── ngrok (optional — skip if not present, user can add later) ───────────────
; Download ngrok from https://ngrok.com/download and place ngrok.exe here
; before running iscc, or copy it into the install folder manually.
Source: "ngrok.exe"; \
    DestDir: "{app}"; \
    Flags: ignoreversion skipifsourcedoesntexist

[Icons]
; Start Menu
Name: "{group}\{#MyAppName}";           Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
; Desktop (optional task)
Name: "{commondesktop}\{#MyAppName}"; \
    Filename: "{app}\{#MyAppExeName}"; \
    Tasks: desktopicon

[Run]
; Offer to launch after install
Filename: "{app}\{#MyAppExeName}"; \
    Description: "Launch {#MyAppName}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Remove database and cache on uninstall (optional — comment out to preserve data)
; Type: filesandordirs; Name: "{localappdata}\TeaChain"
; Leave the database so user data survives reinstall

; ============================================================================
;  [Code] — runtime checks for prerequisites
; ============================================================================
[Code]

{ ── .NET Framework 4.8 check ─────────────────────────────────────────────── }
function IsDotNet48Installed(): Boolean;
var
  Release: Cardinal;
begin
  Result := RegQueryDWordValue(
    HKLM,
    'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full',
    'Release',
    Release) and (Release >= 528040);
end;

{ ── VC++ Redistributable check (looks for 2015-2022 x64) ──────────────────── }
function IsVCRedistInstalled(): Boolean;
var
  Installed: Cardinal;
begin
  Result :=
    RegQueryDWordValue(HKLM,
      'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64',
      'Installed', Installed) and (Installed = 1);
end;

function InitializeSetup(): Boolean;
var
  Msg: String;
  MissingItems: Boolean;
begin
  Result := True;
  MissingItems := False;
  Msg := '';

  if not IsDotNet48Installed() then
  begin
    Msg := Msg + '• .NET Framework 4.8 is required.' + #13#10 +
                 '  Download: https://go.microsoft.com/fwlink/?LinkId=2085155' + #13#10#13#10;
    MissingItems := True;
  end;

  if not IsVCRedistInstalled() then
  begin
    Msg := Msg + '• Visual C++ Redistributable 2022 (x64) is required.' + #13#10 +
                 '  Download: https://aka.ms/vs/17/release/vc_redist.x64.exe' + #13#10#13#10;
    MissingItems := True;
  end;

  if MissingItems then
  begin
    Msg := 'TeaChain requires the following components which are not installed:' +
           #13#10#13#10 + Msg +
           'Please install the above components and then run this installer again.';
    MsgBox(Msg, mbError, MB_OK);
    Result := False;
  end;
end;
