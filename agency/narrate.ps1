param([string]$RequestFile)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$Narration = Get-Content -LiteralPath $RequestFile -Raw -Encoding UTF8 | ConvertFrom-Json
$Speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    if ($Narration.voice -eq 'en-us') {
        $Selection = $Speaker.GetInstalledVoices() | Where-Object {
            $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'en-US'
        } | Select-Object -First 1
        if (-not $Selection) { throw 'An en-US Windows desktop voice is required' }
        $Speaker.SelectVoice($Selection.VoiceInfo.Name)
    } else {
        $Speaker.SelectVoice($Narration.voice)
    }
    if ($Speaker.Voice.Culture.TwoLetterISOLanguageName -ne 'en') {
        throw 'The approved narrator must be English'
    }
    $Speaker.Rate = [int]$Narration.rate
    $Speaker.SetOutputToWaveFile($Narration.path)
    $Speaker.Speak([string]$Narration.text)
    $Speaker.Voice.Name
} finally {
    $Speaker.Dispose()
}
