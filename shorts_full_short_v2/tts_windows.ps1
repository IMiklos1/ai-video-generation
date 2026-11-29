param(
    [Parameter(Mandatory = $true)] [string] $TextFile,
    [Parameter(Mandatory = $true)] [string] $OutputFile,
    [int] $Rate = 1
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$narration = [System.IO.File]::ReadAllText($TextFile, [System.Text.Encoding]::UTF8)
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $english = @($synth.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*'
    })
    if ($english.Count -gt 0) {
        $synth.SelectVoice($english[0].VoiceInfo.Name)
    } else {
        Write-Warning 'No English Windows SAPI voice found. The default system voice may mispronounce the English script.'
    }
    $synth.Rate = [Math]::Max(-10, [Math]::Min(10, $Rate))
    $synth.SetOutputToWaveFile($OutputFile)
    $synth.Speak($narration)
    $synth.SetOutputToNull()
    Write-Host "Narration WAV generated: $OutputFile"
} finally {
    $synth.Dispose()
}
