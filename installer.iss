; Inno Setup script for Biddut Meter
; Bundles the PyInstaller output (which already contains Python + all deps +
; LibreHardwareMonitor DLLs + icon assets) into a single Setup.exe.

#define MyAppName "Biddut Meter"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Zasif Bin Islam"
#define MyAppURL "https://github.com/zasifbinislam-coder/biddut-meter"
#define MyAppExeName "BiddutMeter.exe"

[Setup]
AppId={{A2C5E1F1-9B3D-4F2E-8C7B-6D9E0F1234AB}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
LicenseFile=
OutputBaseFilename=BiddutMeter-Setup-{#MyAppVersion}
OutputDir=dist_installer
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startupicon"; Description: "Launch Biddut Meter automatically at Windows startup"; GroupDescription: "Additional options:"; Flags: unchecked

[Files]
; All output from PyInstaller's dist/BiddutMeter folder
Source: "dist\BiddutMeter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\assets\icon.ico"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\_internal\assets\icon.ico"
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startupicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent shellexec

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
