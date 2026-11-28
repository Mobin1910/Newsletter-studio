; Inno Setup script: builds StephanianKoinonia-Setup-<version>.exe from dist\StephanianKoinonia
;   iscc /DAppVersion=0.1.0 packaging\windows\installer.iss
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{6B0F2E5A-4C1D-4E7B-9A51-3F2C8D9E1A77}
AppName=Stephanian Koinonia Newsletter Generator
AppVersion={#AppVersion}
AppPublisher=St. Stephen's Mar Thoma Church
DefaultDirName={autopf}\Stephanian Koinonia
DefaultGroupName=Stephanian Koinonia
DisableProgramGroupPage=yes
; Installs for the current user without administrator rights.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\release
OutputBaseFilename=StephanianKoinonia-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Stephanian Koinonia Newsletter Generator

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\StephanianKoinonia\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Stephanian Koinonia"; Filename: "{app}\StephanianKoinonia.exe"
Name: "{autodesktop}\Stephanian Koinonia"; Filename: "{app}\StephanianKoinonia.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\StephanianKoinonia.exe"; Description: "Start Stephanian Koinonia"; Flags: nowait postinstall skipifsilent

; Parish data lives in %APPDATA%\StephanianKoinonia and is kept on uninstall.
