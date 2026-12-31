# Apple Assistant prototype

This repository starts the Windows-first, local control layer for the personal assistant. The first vertical slice saves the active desktop Word document to a selected folder and can export a PDF copy.

## Run

Requires Windows 11, Python 3.11 or newer, desktop Microsoft Word, and Windows PowerShell 5.1. The prototype uses only Python's standard library; it does not install packages or call an external AI service.

```powershell
python run.py
```

Open a Word document first. Choose an existing destination folder, then either speak or type a request such as:

```text
Save this as AI-ML Assignment 9 and export as PDF
```

The first version accepts save-as requests and the `Documents`, `Desktop`, and `Downloads` folder names. For a course subfolder or another destination, select it with the folder picker. The assistant shows the exact output paths, refuses to overwrite existing files, and reports a partial result if Word saves the DOCX but PDF export fails.

## Local behavior

- Push-to-talk capture uses the Windows `System.Speech` recognizer when the required local speech components and microphone are available. Speech text is processed on the laptop and is not sent to a cloud speech service.
- Spoken replies use Windows `System.Speech` synthesis when available. Text entry remains available if local voice recognition is unavailable.
- Word control uses a fixed PowerShell helper and the currently open Word document. It does not run arbitrary model-generated commands.
- The activity log is stored under `%LOCALAPPDATA%\PersonalAssistant\activity.jsonl`. It records document task results and output paths, not raw audio or full transcripts.
- The local task runner owns the permission decision. No network listener, remote client, or model provider is connected in this first slice.

## Remote control direction

Remote control means steering a task running on this laptop from a paired phone or other supported client. The host should keep the files, Word session, credentials, and permission checks local. A future remote layer should use explicit pairing, a visible session indicator, disconnect/unpair controls, and an authenticated relay or user-managed private network. It must not expose an unauthenticated control port or give the remote client raw filesystem/shell access. This feature is not implemented yet.

## Current limits

- The prototype operates on one active desktop Word document. Word for the web, college portals, uploads, downloads, troubleshooting, model routing, and remote steering are later adapters.
- Voice requests need to match the documented save-as phrasing. If recognition is unclear, the prototype stops without taking action.
- Existing output files are never replaced by this first version. Choose another name or move the existing file yourself.
- Microsoft Word must already be running with the intended document active.

