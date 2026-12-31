$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$docxSaved = $false
$pdfSaved = $false
$docxPath = $null
$pdfPath = $null

try {
    [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $fileName = [string]$request.file_name
    $folder = [System.IO.Path]::GetFullPath([string]$request.folder)
    $exportPdf = [bool]$request.export_pdf

    if ([string]::IsNullOrWhiteSpace($fileName)) {
        throw "A file name is required."
    }
    if ($fileName -match '[<>:"/\\|?*\x00-\x1f]' -or $fileName -in @(".", "..") -or $fileName.EndsWith(".") -or $fileName.EndsWith(" ")) {
        throw "The file name contains characters that Windows does not allow."
    }
    if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
        throw "The destination folder does not exist. Choose an existing folder."
    }

    $docxPath = Join-Path $folder ($fileName + ".docx")
    if (Test-Path -LiteralPath $docxPath) {
        throw "The DOCX already exists. Choose a different name to avoid overwriting it."
    }
    if ($exportPdf) {
        $pdfPath = Join-Path $folder ($fileName + ".pdf")
        if (Test-Path -LiteralPath $pdfPath) {
            throw "The PDF already exists. Choose a different name to avoid overwriting it."
        }
    }

    try {
        $word = [System.Runtime.InteropServices.Marshal]::GetActiveObject("Word.Application")
    }
    catch {
        throw "Open desktop Microsoft Word and the document you want to save."
    }
    if ($word.Documents.Count -lt 1) {
        throw "No Word document is open. Open the intended document first."
    }
    $document = $word.ActiveDocument
    if ($null -eq $document) {
        throw "Word does not have an active document. Select the document and retry."
    }
    if ([int]$document.SaveFormat -eq 13) {
        throw "The active document is macro-enabled. This first version will not convert it to DOCX because that could remove macros."
    }

    [void]$document.SaveAs2($docxPath, 16)
    $docxItem = Get-Item -LiteralPath $docxPath -ErrorAction SilentlyContinue
    $docxSaved = ($null -ne $docxItem -and $docxItem.Length -gt 0)
    if (-not $docxSaved) {
        throw "Word returned from Save As, but the DOCX file was not found at the requested path."
    }

    if ($exportPdf) {
        [void]$document.ExportAsFixedFormat($pdfPath, 17)
        $pdfItem = Get-Item -LiteralPath $pdfPath -ErrorAction SilentlyContinue
        $pdfSaved = ($null -ne $pdfItem -and $pdfItem.Length -gt 0)
        if (-not $pdfSaved) {
            throw "The DOCX was saved, but the PDF file was not found at the requested path."
        }
    }

    [pscustomobject]@{
        ok = $true
        docx_saved = $docxSaved
        pdf_saved = $pdfSaved
        docx_path = $docxPath
        pdf_path = $pdfPath
        error = $null
    } | ConvertTo-Json -Compress
    exit 0
}
catch {
    [pscustomobject]@{
        ok = $false
        docx_saved = $docxSaved
        pdf_saved = $pdfSaved
        docx_path = $docxPath
        pdf_path = $pdfPath
        error = $_.Exception.Message
    } | ConvertTo-Json -Compress
    exit 2
}

