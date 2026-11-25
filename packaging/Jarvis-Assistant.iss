#define MyAppName "Jarvis Assistant"
#ifndef MyAppVersion
; build_windows.ps1 passes the value from backend\version.py
#define MyAppVersion "0.3.0"
#endif
#ifndef MySourceDir
#define MySourceDir "..\dist\JarvisAssistant"
#endif
#define MyAppPublisher "Tandem Marketing"
#define MyAppPublisherURL "https://tandemarketing.ru"
#define MyAppExeName "JarvisAssistant.exe"

[Setup]
AppId={{6D9C19F4-4EA9-4A99-9D4F-5D2D5A9C2A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppPublisherURL}
AppSupportURL={#MyAppPublisherURL}
AppUpdatesURL={#MyAppPublisherURL}
SetupIconFile=..\frontend\assets\jarvis.ico
DefaultDirName={autopf}\Jarvis Assistant
DefaultGroupName={#MyAppName}
OutputBaseFilename=Jarvis-Assistant-Setup
OutputDir=..\dist
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=no
WizardStyle=modern
WizardImageFile=jarvis-preview.bmp
WizardSmallImageFile=jarvis-preview-small.bmp
Uninstallable=yes
VersionInfoCompany={#MyAppPublisher}
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
#ifdef SignInstaller
; build_windows.ps1 defines the "jarvis" sign tool (signtool + Tandem
; Marketing certificate + RFC 3161 timestamp) and passes /DSignInstaller.
SignTool=jarvis
SignedUninstaller=yes
#endif

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion; Excludes: "backend_runtime\_internal\config\*,backend_runtime\_internal\data\*,backend_runtime\_internal\logs\*,backend_runtime\data\*,backend\data\*,*.env,*.sqlite3,*.sqlite,*.db"
Source: "..\frontend\assets\jarvis.ico"; DestDir: "{app}"; Flags: ignoreversion
#ifdef WithOllama
; Offline Lite payload (prepared by packaging\prepare_offline_payload.ps1):
; the official Ollama installer and the light model, so the customer
; installs once and downloads nothing.
Source: "payload\OllamaSetup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall ignoreversion; Check: not OllamaInstalled
Source: "payload\ollama-models\*"; DestDir: "{%USERPROFILE}\.ollama\models"; Flags: recursesubdirs onlyifdoesntexist uninsneveruninstall
#endif

#ifdef WithOllama
[Run]
Filename: "{tmp}\OllamaSetup.exe"; Parameters: "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES"; StatusMsg: "Устанавливаю локальную модель (Ollama)..."; Flags: waituntilterminated; Check: not OllamaInstalled
#endif

[Icons]
Name: "{autodesktop}\Jarvis Assistant"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\jarvis.ico"; IconIndex: 0
Name: "{group}\Jarvis Assistant"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\jarvis.ico"; IconIndex: 0

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C reg delete ""HKCU\Software\Microsoft\Windows\CurrentVersion\Run"" /v ""Jarvis Assist"" /f"; Flags: runhidden

[Code]
var
  TandemLink: TNewStaticText;

function OllamaInstalled: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'))
    or FileExists(ExpandConstant('{commonpf}\Ollama\ollama.exe'));
end;

procedure TandemLinkClick(Sender: TObject);
var
  ErrorCode: Integer;
begin
  ShellExec('open', '{#MyAppPublisherURL}', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
end;

procedure InitializeWizard;
begin
  TandemLink := TNewStaticText.Create(WizardForm);
  TandemLink.Parent := WizardForm;
  TandemLink.Caption := '© Разработано Tandem Marketing 2026';
  TandemLink.Font.Color := clNavy;
  TandemLink.Font.Style := [fsUnderline];
  TandemLink.Cursor := crHand;
  TandemLink.Left := 20;
  TandemLink.Top := WizardForm.ClientHeight - 34;
  TandemLink.Width := 360;
  TandemLink.Height := 24;
  TandemLink.OnClick := @TandemLinkClick;
end;
