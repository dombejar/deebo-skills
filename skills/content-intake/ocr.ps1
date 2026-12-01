# Windows' built-in OCR (Windows.Media.Ocr) on page images: writes <image>.txt beside each image, one line
# per recognised text line, UTF-8. Called by fetch_text.py; no install needed on Windows 10 or 11.
# Run: powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File ocr.ps1 <image> [<image> ...]
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]

# WinRT calls are async; PowerShell 5.1 waits on them through AsTask.
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-Op($op, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    [void]$task.Wait()
    $task.Result
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { throw 'no OCR language is installed for this user' }
$utf8 = New-Object System.Text.UTF8Encoding $false
$bad = 0
foreach ($img in $args) {
    # one unreadable page must not lose the rest of the batch; it simply gets no .txt
    try {
        $path = (Resolve-Path -LiteralPath $img).Path
        $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        try {
            $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            $result = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $text = ($result.Lines | ForEach-Object { $_.Text }) -join "`n"
            [IO.File]::WriteAllText($path + '.txt', $text, $utf8)
        } finally { $stream.Dispose() }
    } catch { $bad++ }
}
if ($bad) { [Console]::Error.WriteLine("$bad page image(s) could not be read"); exit 1 }


