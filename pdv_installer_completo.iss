; ============================================================
;  PDV - Ponto de Venda
;  Instalador Completo LOCAL (uso próprio / pendrive — NÃO subir ao GitHub)
;  Inclui data\firebase_credentials.json pré-configurado
; ============================================================

#define AppName    "PDV - Caixa Pães Carioca"
#define AppVersion "1.0.46"
#define AppPublisher "paescarioca26-png"
#define AppExeName "PDV.exe"
#define AppURL "https://github.com/paescarioca26-png/pdv-app"

[Setup]
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}/releases
DefaultDirName={localappdata}\Programs\PDV
UsePreviousAppDir=no
DefaultGroupName={#AppName}
AllowNoIcons=no
LicenseFile=
OutputDir=installer
OutputBaseFilename=PDV_Setup_Completo_v{#AppVersion}
SetupIconFile=icon.ico
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
WizardResizable=no
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
CloseApplications=force
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup Completo

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos:"; Flags: checkedonce
Name: "startmenuicon"; Description: "Criar atalho no Menu Iniciar"; GroupDescription: "Atalhos:"; Flags: checkedonce

[Files]
Source: "dist\PDV\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\PDV\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "data\firebase_credentials.json"; DestDir: "{app}\data"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\icon.ico"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon; IconFilename: "{app}\icon.ico"
Name: "{userstartmenu}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: startmenuicon; IconFilename: "{app}\icon.ico"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Executar {#AppName} agora"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Messages]
WelcomeLabel1=Bem-vindo ao instalador completo do [name]
WelcomeLabel2=Este assistente irá instalar o [name/ver] completo (com conexão Firebase) no seu computador.%n%nClique em Avançar para continuar.
