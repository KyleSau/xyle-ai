# Windows wrapper for the cross-platform verification runner.
# Forwards all arguments to scripts/verify.mjs and propagates the exit code.
$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
node (Join-Path $scriptDir "verify.mjs") @args
exit $LASTEXITCODE
