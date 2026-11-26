# Script tao bieu tuong 1-click tren man hinh Desktop Windows
$workDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$targetBat = Join-Path $workDir "Chay_PhanMem_KetCau_NguyenGia.bat"
$desktop = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktop "Ket Cau & BOQ - Nguyen Gia.lnk"

$wsh = New-Object -ComObject WScript.Shell
$sc = $wsh.CreateShortcut($lnkPath)
$sc.TargetPath = $targetBat
$sc.WorkingDirectory = $workDir
$sc.Description = "Phan mem Thiet ke Ket cau & BOQ Nha pho - Cty Xay dung Nguyen Gia"
$sc.IconLocation = "%SystemRoot%\System32\SHELL32.dll,21"
$sc.Save()

Write-Host "Da tao bieu tuong 1-click tren Desktop: $lnkPath" -ForegroundColor Green
