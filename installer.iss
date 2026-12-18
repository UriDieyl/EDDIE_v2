; Script đóng gói bộ cài đặt Windows cho EDDIE (26.12.18.17.01) — Inno Setup 6
#ifndef AppVersion
  #define AppVersion "26.12.18.17.01"
#endif

[Setup]
AppId={{8E7A4C2B-91D4-4F3A-B2E1-EDDIE5000001}
AppName=EDDIE
AppVersion={#AppVersion}
AppPublisher=EDDIE Personal Software
DefaultDirName={autopf}\EDDIE
DefaultGroupName=EDDIE
SetupIconFile=assets\icons\eddie.ico
UninstallDisplayIcon={app}\eddie.ico
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer_out
OutputBaseFilename=EDDIE_Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
CloseApplicationsFilter=EDDIEAssistant.exe
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a Desktop shortcut (Tao bieu tuong EDDIE ngoai Desktop)"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Start EDDIE automatically when Windows starts (Khoi dong cung Windows)"; GroupDescription: "Startup:"

[InstallDelete]
Type: files; Name: "{autodesktop}\EDDIE Assistant.lnk"
Type: files; Name: "{group}\EDDIE Assistant.lnk"

[Files]
Source: "dist\EDDIEAssistant\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "assets\icons\eddie.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "plugins\*"; DestDir: "{app}\plugins"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "HUONG_DAN_NHANH.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\EDDIE"; Filename: "{app}\EDDIEAssistant.exe"; IconFilename: "{app}\eddie.ico"
Name: "{group}\Uninstall EDDIE"; Filename: "{uninstallexe}"; IconFilename: "{app}\eddie.ico"
Name: "{autodesktop}\EDDIE"; Filename: "{app}\EDDIEAssistant.exe"; IconFilename: "{app}\eddie.ico"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "EDDIEAssistant"; ValueData: """{app}\EDDIEAssistant.exe"" --minimized"; Flags: uninsdeletevalue; Tasks: startupicon

[Run]
Filename: "{app}\EDDIEAssistant.exe"; Description: "Launch EDDIE now"; Flags: nowait postinstall

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Sleep(900);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM EDDIEAssistant.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(400);
  Result := '';
end;
