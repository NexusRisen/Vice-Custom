; Vice Custom - Clean Standard Inno Setup 6 Installer Script
; Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (GPL-3.0 + NOTICE)
; Pure declarative Inno Setup (no embedded ZIP dropper, no cmd.exe, no WScript, no hidden netsh).

#ifndef AppVersion
  #define AppVersion "1.1.20"
#endif
#ifndef SourceDir
  #define SourceDir "..\build_out\stage_vc\ViceCustom"
#endif
#ifndef OutputDir
  #define OutputDir "..\build_out\release"
#endif
#ifndef RepoRoot
  #define RepoRoot ".."
#endif

[Setup]
AppId={{A7C9E42B-6F14-4C93-9C8A-5B3E9D112026}
AppName=Vice Custom
AppVersion={#AppVersion}
AppVerName=Vice Custom {#AppVersion}
AppPublisher=NexusRisen (Vice Custom)
AppPublisherURL=https://vicecustom.net
AppSupportURL=https://discord.gg/vicecustom
AppUpdatesURL=https://github.com/NexusRisen/Vice-Custom/releases
DefaultDirName={localappdata}\Programs\Vice Custom
DefaultGroupName=Vice Custom
DisableProgramGroupPage=yes
LicenseFile={#RepoRoot}\LICENSE
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=ViceCustom-{#AppVersion}-Setup
SetupIconFile={#RepoRoot}\assets\icon.ico
UninstallDisplayIcon={app}\ViceCustom.exe
UninstallDisplayName=Vice Custom
WizardStyle=modern
WizardImageFile={#RepoRoot}\assets\installer-sidebar.bmp
WizardSmallImageFile={#RepoRoot}\assets\installer-header.bmp
Compression=lzma2/normal
SolidCompression=no
CloseApplications=yes
CloseApplicationsFilter=ViceCustom.exe,python.exe
RestartApplications=no
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany=NexusRisen (Vice Custom)
VersionInfoDescription=Vice Custom - GTA VI Story Save Editor Installer
VersionInfoProductName=Vice Custom
VersionInfoProductVersion={#AppVersion}.0
VersionInfoCopyright=Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (GPL-3.0)

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Vice Custom\Vice Custom"; Filename: "{app}\ViceCustom.exe"; WorkingDir: "{app}"; Comment: "Vice Custom - GTA VI Story Save Editor"
Name: "{autoprograms}\Vice Custom\Uninstall Vice Custom"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Vice Custom"; Filename: "{app}\ViceCustom.exe"; WorkingDir: "{app}"; Comment: "Vice Custom - GTA VI Story Save Editor"; Tasks: desktopicon

[Run]
Filename: "{app}\ViceCustom.exe"; Description: "{cm:LaunchProgram,Vice Custom}"; Flags: nowait postinstall skipifsilent
