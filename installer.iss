[Setup]
AppId={{8F3C2A71-5D4E-4B8A-9C16-2E7A0B9D4F53}
AppName=anyconvert
AppVersion=0.1.0
DefaultDirName={autopf}\anyconvert
DefaultGroupName=anyconvert
PrivilegesRequired=lowest
OutputBaseFilename=anyconvert-setup
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes

[Files]
Source: "dist\anyconvert\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Icons]
Name: "{group}\anyconvert"; Filename: "{app}\anyconvert.exe"
Name: "{autodesktop}\anyconvert"; Filename: "{app}\anyconvert.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\anyconvert.exe"; Description: "Open anyconvert"; Flags: nowait postinstall skipifsilent
