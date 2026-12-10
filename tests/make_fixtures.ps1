# Erzeugt die Testbilder fuer alle Schriften. Windows setzt Arabisch, Devanagari
# und Thai korrekt zusammen (PIL ohne libraqm kann das nicht).
# Aufruf: powershell -ExecutionPolicy Bypass -File tests\make_fixtures.ps1
Add-Type -AssemblyName System.Drawing
$out = Join-Path $PSScriptRoot "fixtures"
New-Item -ItemType Directory -Force $out | Out-Null
$samples = [ordered]@{
  "de"         = @("Arial",          "Prüfstand Größe: 12,5 mm", "Überdruck bei 3.4 bar - Öl wärmen")
  "en"         = @("Arial",          "The quick brown fox jumps", "over the lazy dog 2026")
  "sr_latn"    = @("Arial",          "Dobar dan! Kako ste?", "Čačak, Đurđevdan, šešir, žaba")
  "fr"         = @("Arial",          "Où est la gare, s'il vous plaît?", "Été, garçon, crème brûlée")
  "sr_cyrl"    = @("Arial",          "Добар дан! Како сте?", "Ђурђевдан, Чачак, шешир, жаба")
  "ru"         = @("Arial",          "Съешь же ещё этих мягких булок", "Добро пожаловать")
  "el"         = @("Arial",          "Καλημέρα κόσμε", "Ευχαριστώ πολύ")
  "zh"         = @("Microsoft YaHei","你好世界", "欢迎使用文字识别")
  "ja"         = @("MS Gothic",      "こんにちは世界", "ありがとうございます")
  "ko"         = @("Malgun Gothic",  "안녕하세요 세계", "감사합니다")
  "ar"         = @("Arial",          "مرحبا بالعالم", "شكرا جزيلا")
  "hi"         = @("Nirmala UI",     "नमस्ते दुनिया", "धन्यवाद")
  "th"         = @("Tahoma",         "สวัสดีชาวโลก", "ขอบคุณมาก")
  "ta"         = @("Nirmala UI",     "வணக்கம் உலகம்", "நன்றி")
  "te"         = @("Nirmala UI",     "నమస్కారం ప్రపంచం", "ధన్యవాదాలు")
}
foreach ($k in $samples.Keys) {
  $font = New-Object System.Drawing.Font($samples[$k][0], 30)
  $bmp = New-Object System.Drawing.Bitmap 900, 200
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $g.Clear([System.Drawing.Color]::White)
  $fmt = New-Object System.Drawing.StringFormat
  if ($k -eq "ar") { $fmt.FormatFlags = [System.Drawing.StringFormatFlags]::DirectionRightToLeft }
  $g.DrawString($samples[$k][1], $font, [System.Drawing.Brushes]::Black, (New-Object System.Drawing.RectangleF(30, 25, 840, 70)), $fmt)
  $g.DrawString($samples[$k][2], $font, [System.Drawing.Brushes]::Black, (New-Object System.Drawing.RectangleF(30, 105, 840, 70)), $fmt)
  $bmp.Save((Join-Path $out "$k.png"), [System.Drawing.Imaging.ImageFormat]::Png)
  [System.IO.File]::WriteAllLines((Join-Path $out "$k.txt"), [string[]]@($samples[$k][1], $samples[$k][2]), (New-Object System.Text.UTF8Encoding($false)))
  $g.Dispose(); $bmp.Dispose()
}
"ok: " + ($samples.Keys -join ", ")

