Unicode true
!include "MUI2.nsh"
!include "x64.nsh"

Name "SmartDoc Scanner"
OutFile "${SETUP}"
InstallDir "$LOCALAPPDATA\Programs\SmartDoc Scanner"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartDocScanner"

!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\SmartDocScanner.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Vietnamese"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Bản SmartDoc Scanner này dành cho Windows 64-bit." /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
  ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
  ${If} $0 < 19041
    MessageBox MB_ICONSTOP "Cần Windows 10 bản 2004 (19041) trở lên, hoặc Windows 11." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Section "SmartDoc Scanner"
  SetRegView 64
  SetOutPath "$INSTDIR"
  File "${PAYLOAD}/SmartDocScanner.exe"
  File "${PAYLOAD}/Huong-dan.txt"
  File "${PAYLOAD}/Third-party-notices.txt"
  SetOutPath "$INSTDIR\ocr"
  File "${PAYLOAD}/ocr/tesseract.exe"
  File "${PAYLOAD}/ocr/Licenses.txt"
  SetOutPath "$INSTDIR\ocr\tessdata"
  File "${PAYLOAD}/ocr/tessdata/eng.traineddata"
  File "${PAYLOAD}/ocr/tessdata/vie.traineddata"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\SmartDoc Scanner.lnk" "$INSTDIR\SmartDocScanner.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "SmartDoc Scanner"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${RELEASE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\SmartDocScanner.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetRegView 64
  Delete "$SMPROGRAMS\SmartDoc Scanner.lnk"
  Delete "$INSTDIR\SmartDocScanner.exe"
  Delete "$INSTDIR\Huong-dan.txt"
  Delete "$INSTDIR\Third-party-notices.txt"
  Delete "$INSTDIR\ocr\tesseract.exe"
  Delete "$INSTDIR\ocr\Licenses.txt"
  Delete "$INSTDIR\ocr\tessdata\eng.traineddata"
  Delete "$INSTDIR\ocr\tessdata\vie.traineddata"
  RMDir "$INSTDIR\ocr\tessdata"
  RMDir "$INSTDIR\ocr"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
