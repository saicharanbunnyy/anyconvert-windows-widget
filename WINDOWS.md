# Windows desktop widget

A round bubble floats on top of your desktop. Drag a file onto it, release on a
format, and the converted file is saved next to the original. Drag the bubble to
move it (it stays a little in from the screen edges so the wheel fits). Right-click
it or its tray icon for Quit, Hide and "Start with Windows".

Build once; give users the single file `anyconvert-setup.exe`.
Users do not need Python.

## Option A: build on a Windows PC
1. Install Python 3.12:  `winget install Python.Python.3.12`
2. Install Inno Setup:   `winget install JRSoftware.InnoSetup`
3. Double-click `build.bat`.
4. The installer is at `Output\anyconvert-setup.exe`.

## Option B: build on GitHub
Put the contents of this folder (including `.github`) at the root of a GitHub
repository and push. Open Actions > "Windows installer" and download the
`anyconvert-setup` artifact when the run finishes.

## What users get
Images, data files and archives work immediately. For other formats, users
install the engines, then restart the app:

    winget install Gyan.FFmpeg
    winget install TheDocumentFoundation.LibreOffice
    winget install JohnMacFarlane.Pandoc
    winget install oschwartz10612.Poppler

Formats whose engine is missing are simply not shown on the wheel.

## Before releasing publicly
- Test the installer on a clean Windows 10 and Windows 11 machine.
- The installer is unsigned, so SmartScreen will warn users. A code-signing
  certificate is needed for public distribution.
- The widget uses Qt (PySide6, LGPL). Include its licence notice when distributing.
- If you bundle the engines yourself, check each one's licence (several are GPL).
