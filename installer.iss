; Inno Setup script for Image Metadata Overlay
;
; Packs the PyInstaller folder build (dist\ImageMetadataOverlay\) into a single
; setup exe. build.ps1 compiles it automatically when Inno Setup 6 is
; installed; by hand, after building the app:
;   ISCC.exe /DAppVersion=1.0.0 installer.iss
;
; Output: dist\ImageMetadataOverlay-Setup-<version>.exe
;
; The app installs per user (no admin rights) to
; %LOCALAPPDATA%\Programs\Image Metadata Overlay. Its address cache lives in
; %LOCALAPPDATA%\ImageMetadataOverlay and is left alone by setup and uninstall.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Image Metadata Overlay"
#define AppExe "ImageMetadataOverlay.exe"
#define BuildDir "dist\ImageMetadataOverlay"

[Setup]
; Never change AppId: it is how setup recognises an earlier install to upgrade.
AppId={{DEBF2627-E7EB-4E2F-BCFD-5062ECEC0D63}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Multiconsult
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=ImageMetadataOverlay-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
; Close a running copy (it locks its DLLs) before files are replaced
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "norwegian"; MessagesFile: "compiler:Languages\Norwegian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Remove the previous version's libraries so an upgrade leaves no stale files
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
