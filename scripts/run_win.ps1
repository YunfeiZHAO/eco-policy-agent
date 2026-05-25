# Run backend and frontend in parallel (honcho replacement for Windows + Python 3.13)
$root = Split-Path -Parent $PSScriptRoot

# Load .env into process environment so child jobs inherit it
if (Test-Path "$root\.env") {
    Get-Content "$root\.env" | Where-Object { $_ -match '^\s*[^#]' -and $_ -match '=' } | ForEach-Object {
        $k, $v = $_ -split '=', 2
        [System.Environment]::SetEnvironmentVariable($k.Trim(), $v.Trim().Trim('"').Trim("'"), 'Process')
    }
}

$bHost = if ($env:BACKEND_HOST)  { $env:BACKEND_HOST  } else { '0.0.0.0' }
$bPort = if ($env:BACKEND_PORT)  { $env:BACKEND_PORT  } else { '8000'    }
$fHost = if ($env:FRONTEND_HOST) { $env:FRONTEND_HOST } else { '0.0.0.0' }
$fPort = if ($env:FRONTEND_PORT) { $env:FRONTEND_PORT } else { '5173'    }

$backendJob = Start-Job -Name backend -WorkingDirectory $root -ScriptBlock {
    param($h, $p)
    uv run uvicorn schema_to_workforce.backend.app:app --reload --reload-exclude .env --host $h --port $p 2>&1
} -ArgumentList $bHost, $bPort

$frontendJob = Start-Job -Name frontend -WorkingDirectory "$root\frontend" -ScriptBlock {
    param($h, $p)
    npm run dev -- --host $h --port $p 2>&1
} -ArgumentList $fHost, $fPort

$ts = { (Get-Date).ToString('HH:mm:ss') }
Write-Host "$(& $ts) system     | backend.1  started (job $($backendJob.Id))"  -ForegroundColor Green
Write-Host "$(& $ts) system     | frontend.1 started (job $($frontendJob.Id))" -ForegroundColor Green
Write-Host "$(& $ts) system     | Ctrl+C to stop both.`n"                       -ForegroundColor Yellow

try {
    while ($true) {
        Receive-Job $backendJob  | ForEach-Object { Write-Host "$(& $ts) backend.1  | $_" -ForegroundColor Cyan    }
        Receive-Job $frontendJob | ForEach-Object { Write-Host "$(& $ts) frontend.1 | $_" -ForegroundColor Magenta }

        if ($backendJob.State  -notin 'Running', 'NotStarted') {
            Write-Host "$(& $ts) system     | backend.1 exited ($($backendJob.State))" -ForegroundColor Red
            break
        }
        if ($frontendJob.State -notin 'Running', 'NotStarted') {
            Write-Host "$(& $ts) system     | frontend.1 exited ($($frontendJob.State))" -ForegroundColor Red
            break
        }

        Start-Sleep -Milliseconds 150
    }
} finally {
    Write-Host "`n$(& $ts) system     | Shutting down..." -ForegroundColor Yellow
    Stop-Job  $backendJob, $frontendJob -ErrorAction SilentlyContinue
    Remove-Job $backendJob, $frontendJob -Force -ErrorAction SilentlyContinue
}
