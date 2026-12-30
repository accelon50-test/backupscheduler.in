<#
.SYNOPSIS
  Backup Scheduler 5.32 fix — non-interactive VMware VM backup (reference
  implementation of the documented behavior: OVA export for powered-off VMs,
  snapshot disk copy for running VMs).

.DESCRIPTION
  THE FIX: the credential is rebuilt INSIDE this child process from a
  DPAPI-protected stash file created by the parent under the SAME Windows
  user, and Connect-VIServer is always called with -Credential. The host is
  launched with -NonInteractive -NoProfile and no console, so PowerCLI can
  never fall back to "Enter the VMware password.".

  Reconcile the backup mechanics below with the existing engine in
  vaultis/addon/runtime.py when integrating; the credential handoff and
  non-interactive guarantees are the part that must be kept verbatim.

  Exit codes: 0 = success, 1 = failure (message on stdout prefixed 'BS:').
#>
param(
    [Parameter(Mandatory = $true)][string]$CredFile,
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][string]$User,
    [Parameter(Mandatory = $true)][string]$VMs,          # comma-separated names
    [Parameter(Mandatory = $true)][string]$Destination,
    [switch]$Zip,
    [switch]$AcceptSelfSignedCert
)

$ErrorActionPreference = 'Stop'
$ConfirmPreference     = 'None'
$ProgressPreference    = 'SilentlyContinue'
$vi = $null

try {
    Import-Module VMware.VimAutomation.Core -ErrorAction Stop

    $certAction = if ($AcceptSelfSignedCert) { 'Ignore' } else { 'Fail' }
    Set-PowerCLIConfiguration -InvalidCertificateAction $certAction -Scope Session -Confirm:$false | Out-Null

    # --- credential handoff (the fix) -------------------------------------
    if (-not (Test-Path -LiteralPath $CredFile)) {
        throw "Credential stash missing: $CredFile (parent must create it under this Windows account)"
    }
    $encrypted = (Get-Content -LiteralPath $CredFile -Raw).Trim()
    $secure    = ConvertTo-SecureString $encrypted          # DPAPI, current user
    $cred      = [System.Management.Automation.PSCredential]::new($User, $secure)

    # ALWAYS -Credential: never let PowerCLI prompt for a password.
    $vi = Connect-VIServer -Server $Server -Credential $cred -ErrorAction Stop
    Write-Output ("BS: connected to {0} as {1}" -f $Server, $User)

    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    $stamp = Get-Date -Format 'yyyy_MM_dd-HH_mm_ss'

    foreach ($name in ($VMs -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $vm    = Get-VM -Name $name -ErrorAction Stop
        $vmDir = Join-Path $Destination ("{0}-{1}" -f $vm.Name, $stamp)
        New-Item -ItemType Directory -Force -Path $vmDir | Out-Null

        if ($vm.PowerState -eq 'PoweredOff') {
            # Documented 5.32 behavior: OVA export for powered-off VMs.
            Export-VApp -VM $vm -Destination $vmDir -Format Ova -ErrorAction Stop | Out-Null
            Write-Output ("BS: OVA export complete for {0}" -f $vm.Name)
        }
        else {
            # Documented 5.32 behavior: temporary snapshot + disk copy for
            # running VMs; the snapshot is ALWAYS removed in finally.
            $snap = New-Snapshot -VM $vm -Name ("BackupScheduler-{0}" -f $stamp) `
                        -Description 'Temporary backup snapshot (Backup Scheduler)' `
                        -Quiesce:$false -ErrorAction Stop
            try {
                Get-HardDisk -VM $vm | ForEach-Object {
                    Copy-HardDisk -HardDisk $_ -DestinationPath $vmDir -ErrorAction Stop | Out-Null
                }
                # Configuration manifest for restore (name, CPU, RAM, disks).
                $manifest = [ordered]@{
                    Name       = $vm.Name
                    NumCpu     = $vm.NumCpu
                    MemoryGB   = $vm.MemoryGB
                    GuestId    = $vm.GuestId
                    PowerState = [string]$vm.PowerState
                    Disks      = @(Get-HardDisk -VM $vm | Select-Object Name, CapacityGB, FileName)
                }
                $manifest | ConvertTo-Json -Depth 4 |
                    Set-Content -LiteralPath (Join-Path $vmDir 'vm-config.json') -Encoding utf8
                Write-Output ("BS: snapshot disk copy complete for {0}" -f $vm.Name)
            }
            finally {
                Remove-Snapshot -Snapshot $snap -Confirm:$false -ErrorAction Stop
            }
        }

        if ($Zip) {
            Compress-Archive -Path (Join-Path $vmDir '*') -DestinationPath ("{0}.zip" -f $vmDir) -Force
            Remove-Item -LiteralPath $vmDir -Recurse -Force
            Write-Output ("BS: zipped output for {0}" -f $vm.Name)
        }
    }

    Write-Output 'BS: SUCCESS'
    exit 0
}
catch {
    Write-Output ("BS: ERROR {0}" -f $_.Exception.Message)
    exit 1
}
finally {
    if ($vi) { Disconnect-VIServer -Server $vi -Confirm:$false -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $CredFile) {
        Remove-Item -LiteralPath $CredFile -Force -ErrorAction SilentlyContinue
    }
}
