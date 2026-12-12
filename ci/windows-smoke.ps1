$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$env:FIXTURE = Join-Path $env:RUNNER_TEMP 'ssh-to-code-release-smoke'
New-Item -ItemType Directory $env:FIXTURE | Out-Null
$rootfs = Join-Path $env:FIXTURE 'ubuntu-base.tar.gz'
Invoke-WebRequest -Uri 'https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-amd64.tar.gz' -OutFile $rootfs
try {
    wsl.exe --import release-smoke (Join-Path $env:FIXTURE 'ubuntu') $rootfs --version 2
    wsl.exe --distribution release-smoke --exec /bin/true
} catch {
    Write-Host 'Trying the installed WSL 1 backend.'
    try { wsl.exe --unregister release-smoke 2>$null } catch { Write-Host 'No existing WSL fixture to clean up.' }
    wsl.exe --import release-smoke (Join-Path $env:FIXTURE 'ubuntu-legacy') $rootfs --version 1
    wsl.exe --distribution release-smoke --exec /bin/true
}
wsl.exe --distribution release-smoke --exec uname -srv

@'
import os
from pathlib import Path
import paramiko

key = paramiko.RSAKey.generate(2048)
name = Path(os.environ["FIXTURE"]) / "id_rsa"
key.write_private_key_file(str(name))
name.with_suffix(".pub").write_text(f"{key.get_name()} {key.get_base64()}\n", encoding="ascii")
'@ | python -
$idFile = Join-Path $env:FIXTURE 'id_rsa'
icacls.exe $idFile /inheritance:r /grant:r "${env:USERNAME}:(R)"

$bootstrap = Join-Path $env:FIXTURE 'bootstrap.sh'
$unixScript = (Get-Content (Join-Path $PSScriptRoot 'windows-ubuntu-bootstrap.sh') -Raw) -replace "`r", ''
[IO.File]::WriteAllText($bootstrap, $unixScript)
$wslBootstrap = (wsl.exe --distribution release-smoke --exec wslpath -u $bootstrap).Trim()
wsl.exe --distribution release-smoke --exec /bin/bash $wslBootstrap

$hostKey = (wsl.exe --distribution release-smoke --exec cat /etc/ssh/ssh_host_ed25519_key.pub).Trim() -split '\s+'
$ossh = Join-Path $env:USERPROFILE '.ssh'
$null = New-Item -ItemType Directory $ossh -Force
Add-Content -Encoding ascii (Join-Path $ossh 'known_hosts') "[127.0.0.1]:22222 $($hostKey[0]) $($hostKey[1])"
$idConfig = $idFile.Replace('\', '/')
$sshConfig = Join-Path $env:FIXTURE 'ssh-config'
@"
Host release-smoke
    HostName 127.0.0.1
    Port 22222
    User smoke
    IdentityFile "$idConfig"
    IdentitiesOnly yes
    BatchMode yes
    StrictHostKeyChecking yes
"@ | Set-Content -Encoding ascii $sshConfig
$ssh = Join-Path $env:WINDIR 'System32\OpenSSH\ssh.exe'
& $ssh -F $sshConfig release-smoke 'uname -s'

$archive = Join-Path $env:FIXTURE 'vscode.zip'
Invoke-WebRequest -Uri 'https://update.code.visualstudio.com/latest/win32-x64-archive/stable' -OutFile $archive
$code = Join-Path $env:FIXTURE 'VS Code'
Expand-Archive $archive $code
$data = Join-Path $code 'data\user-data'
$settingsDir = Join-Path $data 'User'
$null = New-Item -ItemType Directory $settingsDir -Force
@{
    'remote.SSH.path' = $ssh
    'remote.SSH.configFile' = $sshConfig
    'remote.SSH.remotePlatform' = @{ 'release-smoke' = 'linux' }
    'remote.SSH.useLocalServer' = $false
    'security.workspace.trust.enabled' = $false
    'window.openFoldersInNewWindow' = 'on'
    'workbench.startupEditor' = 'none'
    'update.mode' = 'none'
} | ConvertTo-Json | Set-Content (Join-Path $settingsDir 'settings.json')
$codeBin = Join-Path $code 'bin'
$env:PATH = "$codeBin;$env:PATH"
& (Join-Path $codeBin 'code.cmd') --install-extension ms-vscode-remote.remote-ssh
Get-Content (Join-Path $codeBin 'code.cmd')
& (Join-Path $codeBin 'code.cmd') --version
@'
import shutil
from vscode_integration import VSCodeRemote

print("code.cmd from Python:", shutil.which("code.cmd"))
try:
    command, _ = VSCodeRemote._cli()
    print("CLI prefix:", command)
    result = VSCodeRemote._run_cli("--version")
    print("CLI exit, stdout, stderr:", result.returncode, repr(result.stdout), repr(result.stderr))
except (OSError, TimeoutError) as error:
    print(type(error).__name__, str(error))
'@ | python -
ssh-browse --doctor
try {
    @'
from pathlib import Path
import os

from ssh_dir_browser import DirectoryBrowser
from ssh_handler import SSHHandler

ssh = SSHHandler("127.0.0.1", "smoke", 22222, str(Path(os.environ["FIXTURE"]) / "id_rsa"))
assert ssh.connect()
try:
    browser = DirectoryBrowser(ssh, vscode_host="release-smoke")
    path = ssh.open_sftp().normalize(".")
    assert browser.load_directory(path), browser.status_message
    browser.navigate_to("My Project")
    assert browser.current_path == "/home/smoke/My Project", browser.current_path
    assert browser.make_folder("New Folder") == "Created folder: New Folder"
    assert browser.load_directory(browser.current_path)
    assert ("New Folder", "dir") in browser.items
    ok, message = browser.open_in_vscode()
    assert ok, message
    print(message)
    browser.selected_index = browser.items.index(("Release Smoke.code-workspace", "file"))
    ok, message = browser.open_in_vscode()
    assert ok, message
    print(message)
finally:
    ssh.disconnect()
'@ | python -

    $end = [DateTime]::UtcNow.AddMinutes(3)
    while ([DateTime]::UtcNow -lt $end) {
        $sshLogs = Get-ChildItem "$data\logs" -Recurse -Filter '*Remote - SSH*.log' -ErrorAction SilentlyContinue
        $connected = $sshLogs | Select-String -Pattern 'Resolved "ssh-remote\+release-smoke" to'
        $metadata = Get-ChildItem "$data\User\workspaceStorage" -Recurse -Filter workspace.json -ErrorAction SilentlyContinue
        $paths = $metadata | ForEach-Object { [Uri]::UnescapeDataString((Get-Content $_.FullName -Raw)) }
        $folder = $paths -match 'ssh-remote\+release-smoke/home/smoke/My Project"'
        $workspace = $paths -match 'ssh-remote\+release-smoke/home/smoke/My Project/Release Smoke.code-workspace"'
        if ($connected -and $folder -and $workspace) {
            Write-Host 'Windows VS Code connected over SSH and opened the remote folder and workspace.'
            exit 0
        }
        Start-Sleep -Seconds 5
    }
    throw 'The VS Code logs and workspace state did not confirm both SSH windows.'
} finally {
    Get-ChildItem "$data\logs" -Recurse -Filter '*Remote - SSH*.log' -ErrorAction SilentlyContinue | ForEach-Object {
        Get-Content $_.FullName -Tail 50 | Where-Object { $_ -notmatch '(?i)(token|password|passphrase)' }
    }
}
