# Speak every narration line with the Windows zh-TW voice into out/vo/<id>.wav (48 kHz mono 16-bit),
# and write the phonemes the voice used to out/vo/phonemes.txt so readings can be checked without listening.
param([int]$Rate = 0)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$lines = Get-Content -Raw -Encoding UTF8 (Join-Path $here 'narration.json') | ConvertFrom-Json
$outDir = Join-Path $here 'out\vo'
New-Item -ItemType Directory -Force $outDir | Out-Null
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$report = New-Object System.Collections.Generic.List[string]
foreach ($l in $lines) {
    $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $s.SelectVoice('Microsoft Hanhan Desktop')
    $s.Rate = $Rate
    $script:ph = New-Object System.Text.StringBuilder
    $s.add_PhonemeReached({ param($sender, $e) [void]$script:ph.Append($e.Phoneme + ' ') })
    $path = Join-Path $outDir ($l.id + '.wav')
    $s.SetOutputToWaveFile($path, $fmt)
    $s.Speak($l.say)
    $s.Dispose()
    $report.Add($l.id + "`t" + $l.say + "`n`t" + $script:ph.ToString())
}
$report | Out-File -Encoding utf8 (Join-Path $outDir 'phonemes.txt')
Write-Output ("spoke {0} lines" -f $lines.Count)
