; Script đóng gói bộ cài đặt Windows chuyên nghiệp cho EDDIE Assistant v5 (Inno Setup 6)
#ifndef AppVersion
  #define AppVersion "5.0.0"
#endif

[Setup]
AppId={{8E7A4C2B-91D4-4F3A-B2E1-EDDIE5000001}
AppName=EDDIE Assistant
AppVersion={#AppVersion}
AppPublisher=EDDIE Personal Software
DefaultDirName={autopf}\EDDIEAssistant
DefaultGroupName=EDDIE Assistant
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer_out
OutputBaseFilename=EDDIEAssistant_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a Desktop shortcut (Tao bieu tuong ngoai Desktop)"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Start EDDIE automatically when Windows starts (Khoi dong cung Windows)"; GroupDescription: "Startup:"

[Files]
Source: "dist\EDDIEAssistant.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "plugins\*"; DestDir: "{app}\plugins"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "HUONG_DAN_NHANH.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\EDDIE Assistant"; Filename: "{app}\EDDIEAssistant.exe"
Name: "{group}\Uninstall EDDIE Assistant"; Filename: "{uninstallexe}"
Name: "{autodesktop}\EDDIE Assistant"; Filename: "{app}\EDDIEAssistant.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "EDDIEAssistant"; ValueData: """{app}\EDDIEAssistant.exe"" --minimized"; Flags: uninsdeletevalue; Tasks: startupicon

[Run]
Filename: "{app}\EDDIEAssistant.exe"; Description: "Launch EDDIE Assistant now"; Flags: nowait postinstall skipifsilent
