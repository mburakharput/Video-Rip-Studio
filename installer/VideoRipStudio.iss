#define AppVersion "0.3.1"
[Setup]
AppId={{753B27C6-173F-4B53-A6DB-9048685C2F8D}
AppName=Video Rip Studio
AppVersion={#AppVersion}
AppPublisher=mburakharput
AppPublisherURL=https://github.com/mburakharput/video-rip-studio
AppSupportURL=https://github.com/mburakharput/video-rip-studio/issues
AppUpdatesURL=https://github.com/mburakharput/video-rip-studio/releases
DefaultDirName={localappdata}\Programs\VideoRipStudio
DefaultGroupName=Video Rip Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\release
OutputBaseFilename=VideoRipStudio-Setup-{#AppVersion}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\VideoRipStudio.exe
CreateUninstallRegKey=not TestMode
CloseApplications=yes
RestartApplications=no
LicenseFile=..\LICENSE

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked; Check: not TestMode

[Files]
Source: "..\dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Video Rip Studio"; Filename: "{app}\VideoRipStudio.exe"; Check: not TestMode
Name: "{autodesktop}\Video Rip Studio"; Filename: "{app}\VideoRipStudio.exe"; Tasks: desktopicon; Check: not TestMode

[Run]
Filename: "{app}\VideoRipStudio.exe"; Description: "{cm:LaunchProgram,Video Rip Studio}"; Flags: nowait postinstall skipifsilent

[Code]
function TestMode: Boolean;
begin
  Result := ExpandConstant('{param:testmode|0}') = '1';
end;
