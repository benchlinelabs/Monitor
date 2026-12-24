#define MyAppName "Benchline Monitor"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Benchline"
#define MyAppExeName "Monitor.exe"

[Setup]
AppId={{9A65C2D4-7B21-4E9A-8C33-2A74E9D81124}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Benchline\Monitor
DefaultGroupName={#MyAppName}
OutputDir=..\dist
OutputBaseFilename=Monitor-Setup-{#MyAppVersion}
SetupIconFile=..\geomoni\static\assets\monitor_app.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\Monitor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent
