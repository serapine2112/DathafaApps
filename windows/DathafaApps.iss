[Setup]
AppId={{4B097A7F-707E-444E-A78F-14943C680C32}
AppName=DathafaApps
AppVersion=1.3.0
AppPublisher=DathafaApps
DefaultDirName={localappdata}\Programs\DathafaApps
DefaultGroupName=DathafaApps
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
WizardStyle=modern dynamic
SetupIconFile=DathafaApps.ico
UninstallDisplayIcon={app}\DathafaApps.exe
OutputDir=..\dist
OutputBaseFilename=DathafaApps-Setup
Compression=zip/1
SolidCompression=no
SetupLogging=no
Uninstallable=not PortableMode
UsePreviousAppDir=no
CloseApplications=no

[Tasks]
Name: "desktopicon"; Description: "Buat pintasan DathafaApps di desktop"; GroupDescription: "Pintasan"; Check: not PortableMode

[Files]
Source: "..\dist\DathafaApps\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\.venv\win-build\vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsRuntime

[InstallDelete]
Type: files; Name: "{userprograms}\AyamLens.lnk"; Check: UpgradeFromPreviousName
Type: files; Name: "{userdesktop}\AyamLens.lnk"; Check: UpgradeFromPreviousName

[Icons]
Name: "{autoprograms}\DathafaApps"; Filename: "{app}\DathafaApps.exe"; Check: not PortableMode
Name: "{autodesktop}\DathafaApps"; Filename: "{app}\DathafaApps.exe"; Tasks: desktopicon; Check: not PortableMode

[Run]
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /norestart"; StatusMsg: "Menyiapkan Microsoft Visual C++ x64..."; Check: NeedsRuntime; Flags: waituntilterminated
Filename: "{app}\DathafaApps.exe"; Description: "Buka DathafaApps"; Flags: nowait postinstall skipifsilent

[Messages]
WelcomeLabel1=Selamat datang di DathafaApps
WelcomeLabel2=Program ini memasang DathafaApps, model YOLO, dan model bahasa Qwen pada komputer Anda.%n%nTutup DathafaApps sebelum memperbarui aplikasi. Jika diperlukan, Anda akan diminta memasang Microsoft Visual C++ x64.
ButtonNext=&Lanjut >
ButtonBack=< &Kembali
ButtonCancel=&Batal
ButtonInstall=&Pasang
ButtonFinish=&Selesai
FinishedHeadingLabel=DathafaApps siap digunakan
FinishedLabel=Buka DathafaApps dari menu Start atau pintasan desktop. Biarkan jendela aplikasi tetap terbuka saat melihat rekap atau melakukan skrining.

[Code]
function PortableMode: Boolean;
begin
  Result := ExpandConstant('{param:PORTABLE|0}') = '1';
end;

function UpgradeFromPreviousName: Boolean;
var
  Name: string;
begin
  Result := not PortableMode and
    RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{4B097A7F-707E-444E-A78F-14943C680C32}_is1', 'DisplayName', Name)
    and (Pos('AyamLens', Name) = 1);
end;

function NeedsRuntime: Boolean;
var
  Minor: Cardinal;
  Installed: Cardinal;
begin
  Result := not PortableMode and not (
    RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed)
    and (Installed = 1)
    and RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Minor', Minor)
    and (Minor >= 44));
end;
