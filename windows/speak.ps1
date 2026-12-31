$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$text = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($text)) {
    exit 0
}

$speaker = $null
try {
    Add-Type -AssemblyName System.Speech
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $speaker.Speak($text)
}
catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
finally {
    if ($null -ne $speaker) {
        $speaker.Dispose()
    }
}

