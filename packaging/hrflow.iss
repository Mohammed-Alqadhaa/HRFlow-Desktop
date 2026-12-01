; Inno Setup script for HRFlow Desktop.
; Per-user install by default (no administrator rights needed); works fully offline.
; Build: ISCC packaging\hrflow.iss   (after PyInstaller has produced dist\HRFlow)

#define AppName "HRFlow Desktop"
; The build script passes the application version (/DAppVersion=...) read from src\hrflow\__init__.py;
; the value below is used only when the script is compiled by hand and is kept equal by a test.
#ifndef AppVersion
  #define AppVersion "1.3.0.dev6"
#endif
; Windows file properties accept numbers only (1.3.0), so a development or release-candidate
; suffix lives in AppVersion and in the file name, not here.
#ifndef AppNumericVersion
  #define AppNumericVersion "1.3.0"
#endif
#define AppExe "HRFlow.exe"
#define Root ".."

[Setup]
AppId={{6B1E2C7A-4F3D-4C8B-9E51-2D7A0F6C9B13}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=HRFlow Desktop
DefaultDirName={autopf}\HRFlow Desktop
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Root}\dist\installer
OutputBaseFilename=HRFlow-Desktop-{#AppVersion}-Setup
SetupIconFile={#Root}\src\hrflow\resources\hrflow.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile={#Root}\LICENSE
CloseApplications=yes
VersionInfoVersion={#AppNumericVersion}
VersionInfoProductName={#AppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Root}\dist\HRFlow\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs
Source: "{#Root}\docs\USER_GUIDE_EN.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "{#Root}\docs\USER_GUIDE_AR.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "{#Root}\docs\screenshots\*"; DestDir: "{app}\docs\screenshots"; Flags: ignoreversion
Source: "{#Root}\SECURITY.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "{#Root}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autoprograms}\{#AppName} - Example files"; Filename: "{app}\examples"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; Settings and saved profiles in %APPDATA%\HRFlow are user data and are kept on uninstall.
