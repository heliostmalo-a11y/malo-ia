; Installateur de Malo-IA. Se compile avec fabriquer.py, qui prépare le dossier {#Contenu}.
#ifndef Nom
  #define Nom "Malo-IA"
#endif
#ifndef Ident
  #define Ident "{{5B0C1B0E-6E0B-4B0B-9D0E-3C6E5F0A7A11}"
#endif

; Créés par Malo-IA et Strata après l'installation.
#define Donnees "models|modules|ollama|polystrata|packs|mtp|dflash2|components|conversation-spill|install|marks|etat"
#define Conversations "fenetre|agent|qwen"

[Setup]
AppId={#Ident}
AppName={#Nom}
AppVersion={#Version}
AppPublisher=heliostmalo-a11y
AppPublisherURL=https://github.com/heliostmalo-a11y/malo-ia
DefaultDirName={sd}\{#Nom}
AppendDefaultDirName=yes
DisableDirPage=no
DisableProgramGroupPage=yes
ChangesEnvironment=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
LicenseFile={#Contenu}\LICENCES.txt
SetupIconFile={#Contenu}\app\malo_ia.ico
UninstallDisplayIcon={app}\app\malo_ia.ico
OutputDir={#Sortie}
OutputBaseFilename={#Nom}-Installation
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
#ifndef Essai
AppMutex=Malo_IA
#endif

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
fr.SelectDirLabel3=Choisissez un disque rapide (SSD NVMe) avec 15 à 135 Go libres selon l'IA : elle sera téléchargée au même endroit.

[InstallDelete]
; Mise à jour : repartir de programmes propres. L'IA, les réglages et les conversations ne sont pas ici.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\terminal\current"

[Files]
Source: "{#Contenu}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autodesktop}\{#Nom}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\malo_ia.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\malo_ia.ico"
Name: "{autoprograms}\{#Nom}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\malo_ia.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\malo_ia.ico"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\malo_ia.pyw"""; WorkingDir: "{app}\app"; Description: "Continuer : contrôler le PC et télécharger l'IA"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\commande"
Type: filesandordirs; Name: "{app}\terminal\current"
Type: files; Name: "{app}\LICENCES.txt"
Type: dirifempty; Name: "{app}\terminal"
Type: dirifempty; Name: "{app}"

[Code]
function EstAscii(S: String): Boolean;
var
  I: Integer;
begin
  Result := True;
  for I := 1 to Length(S) do
    if Ord(S[I]) > 126 then
      Result := False;
end;

// Vrai si le dossier est vide, ou s'il ne reste que l'IA et les données gardées par une désinstallation.
function DossierLibre(D: String): Boolean;
var
  R: TFindRec;
begin
  Result := True;
  if FindFirst(AddBackslash(D) + '*', R) then
  try
    repeat
      if (R.Name <> '.') and (R.Name <> '..') and ((Pos('|' + Lowercase(R.Name) + '|', '|{#Donnees}|{#Conversations}|config.json|.env|') = 0) or not DirExists(AddBackslash(D) + 'etat')) then
        Result := False;
    until not FindNext(R);
  finally
    FindClose(R);
  end;
end;

// Vide si le dossier convient, sinon la raison. L'installateur remplace des sous-dossiers : il ne doit jamais tomber sur ceux d'un autre programme.
function Probleme(D: String): String;
begin
  Result := '';
  if not EstAscii(D) then
    Result := 'Le chemin du dossier contient un accent, et le moteur ne sait pas le lire. Choisissez par exemple D:\Malo-IA.'
  else if Length(RemoveBackslash(D)) < 4 then
    Result := 'Choisissez un dossier, pas la racine du disque. Par exemple D:\Malo-IA.'
  else if Length(D) > 60 then
    Result := 'Le chemin du dossier est trop long. Choisissez par exemple D:\Malo-IA.'
  else if (Pos(Uppercase(ExpandConstant('{commonpf}')), Uppercase(D)) = 1) or (Pos(Uppercase(ExpandConstant('{commonpf32}')), Uppercase(D)) = 1) then
    Result := 'Malo-IA range ses réglages dans son dossier, et Windows l''interdit dans « Program Files ». Choisissez par exemple D:\Malo-IA.'
  else if DirExists(D) and not DossierLibre(D) and not (FileExists(AddBackslash(D) + 'unins000.exe') and FileExists(AddBackslash(D) + 'app\malo_ia.pyw')) then
    Result := 'Ce dossier contient déjà autre chose. Choisissez un dossier vide ou un nouveau nom.';
end;

function NextButtonClick(Page: Integer): Boolean;
var
  P: String;
begin
  Result := True;
  if Page = wpSelectDir then
  begin
    P := Probleme(WizardDirValue);
    if P <> '' then
    begin
      SuppressibleMsgBox(P, mbError, MB_OK, IDOK);
      Result := False;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := Probleme(WizardDirValue);
end;

procedure Effacer(Noms: String);
var
  N: String;
  I: Integer;
begin
  while Noms <> '' do
  begin
    I := Pos('|', Noms);
    if I = 0 then I := Length(Noms) + 1;
    N := ExpandConstant('{app}\') + Copy(Noms, 1, I - 1);
    Delete(Noms, 1, I);
    if DirExists(N) then
      DelTree(N, True, True, True);
  end;
end;

// En désinstallation silencieuse, rien de personnel n'est effacé, sauf avec /TOUT=oui.
function Demander(Texte: String): Boolean;
var
  Defaut: Integer;
begin
  Defaut := IDNO;
  if ExpandConstant('{param:TOUT|non}') = 'oui' then
    Defaut := IDYES;
  Result := SuppressibleMsgBox(Texte, mbConfirmation, MB_YESNO or MB_DEFBUTTON2, Defaut) = IDYES;
end;

// Ajoute ou retire le dossier de la commande « malo » dans le PATH de l'utilisateur, sans toucher au reste.
procedure ReglerPath(Ajouter: Boolean);
var
  P, D: String;
  I: Integer;
begin
  D := ExpandConstant('{app}\commande');
  P := '';
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', P) and RegValueExists(HKCU, 'Environment', 'Path') then
    Exit;
  I := Pos(';' + Uppercase(D) + ';', ';' + Uppercase(P) + ';');
  if Ajouter and (I = 0) then
  begin
    if (P <> '') and (P[Length(P)] <> ';') then
      P := P + ';';
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', P + D);
  end
  else if not Ajouter and (I > 0) then
  begin
    if I > 1 then
      Delete(P, I - 1, Length(D) + 1)
    else
      Delete(P, 1, Length(D) + 1);
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', P);
  end;
end;

procedure CurStepChanged(Etape: TSetupStep);
begin
  if Etape = ssPostInstall then
    ReglerPath(True);
end;

procedure CurUninstallStepChanged(Etape: TUninstallStep);
begin
  if Etape = usUninstall then
    ReglerPath(False);
  if Etape <> usPostUninstall then
    Exit;
  if DirExists(ExpandConstant('{app}\models')) or DirExists(ExpandConstant('{app}\ollama')) or DirExists(ExpandConstant('{app}\polystrata')) then
    if Demander('Supprimer aussi l''IA téléchargée (3 à 80 Go) et les réglages ?' + #13#10#13#10 + 'Répondez Non pour les garder en vue d''une réinstallation. Une copie rangée sur un autre disque ne sera pas supprimée.') then
      Effacer('{#Donnees}');
  if DirExists(ExpandConstant('{app}\fenetre')) or DirExists(ExpandConstant('{app}\agent')) or DirExists(ExpandConstant('{app}\qwen')) then
    if Demander('Supprimer aussi vos conversations ? Cette suppression est définitive.') then
      Effacer('{#Conversations}');
  RemoveDir(ExpandConstant('{app}'));
end;
