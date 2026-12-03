[Setup]
AppName=PC Booster
AppVersion=1.0
DefaultDirName={autopf}\PCBooster
OutputDir=output
OutputBaseFilename=PCBooster_Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=admin
DisableProgramGroupPage=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "dist\pcbooster.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\PC Booster"; Filename: "{app}\pcbooster.exe"
Name: "{autoprograms}\PC Booster"; Filename: "{app}\pcbooster.exe"

[Run]
Filename: "{app}\pcbooster.exe"; Flags: nowait postinstall skipifsilent
