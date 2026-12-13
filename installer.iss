#define MyAppName "Susler Hub"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "2Team2"
#define MyAppExeName "susler_hub.exe"

[Setup]
AppId={{8C7E2B4A-5F19-4C3B-9D6E-1A2B3C4D5E6F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=output_installer
OutputBaseFilename=SuslerHub_Setup_{#MyAppVersion}
SetupIconFile=hub_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Основная сборка PyInstaller (--onedir)
Source: "dist\susler_hub\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; Конфиг и иконка (если не попали внутрь dist\susler_hub)
Source: "apps.json"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "hub_icon.ico"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

; Видео, фон, звук и аватары (раскомментируй/подправь под свои папки)
Source: "1213.mp4"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "LOL.mp4"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "SECRET.mp4"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "voices of the void.jpg"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "steam_achievement.mp3"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "*.mp3"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "creators\*"; DestDir: "{app}\creators"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "apps\*"; DestDir: "{app}\apps"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent