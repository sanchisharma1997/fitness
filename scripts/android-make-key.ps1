# Makes the app's upload key for Google Play, OUTSIDE the repo. Run it once, yourself:
#   powershell -ExecutionPolicy Bypass -File scripts\android-make-key.ps1
# It asks you for a password. Keep the password in your password manager and back up the whole folder
# (for example to a USB stick or your Google Drive). Without them, new versions can't be uploaded until
# Google resets the key, which takes days.
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:USERPROFILE 'fitness-squad-keys'
$key = Join-Path $dir 'upload.jks'
$keytool = 'C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe'
if (Test-Path $key) { throw "There is already a key at $key. Never make a second one: back that one up instead." }
New-Item -ItemType Directory -Force $dir | Out-Null

$secure = Read-Host 'Choose a password for the key (at least 8 characters)' -AsSecureString
$again = Read-Host 'Type it again' -AsSecureString
$plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
$check = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($again))
if ($plain -ne $check) { throw 'The two passwords are different. Run it again.' }
if ($plain.Length -lt 8) { throw 'Use at least 8 characters.' }

& $keytool -genkeypair -keystore $key -storetype PKCS12 -alias upload -keyalg RSA -keysize 4096 -validity 10000 `
  -dname 'CN=Fitness Squad' -storepass $plain -keypass $plain
if ($LASTEXITCODE -ne 0) { throw 'keytool could not make the key.' }

# The Android build reads this file (frontend/android/app/build.gradle). It stays in this folder, never in the repo.
@"
storeFile=$($key -replace '\\', '/')
storePassword=$plain
keyAlias=upload
keyPassword=$plain
"@ | Set-Content -Encoding ascii (Join-Path $dir 'keystore.properties')

& $keytool -list -v -keystore $key -storepass $plain | Select-String 'SHA1:|SHA256:'
Write-Host "`nDone. Your upload key is in $dir. Back up that folder now."
