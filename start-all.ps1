#Requires -Version 5.1
<#
.SYNOPSIS
    红军长征足迹数字展系统 —— 一键启动 / 停止前后端。

.DESCRIPTION
    启动：
      1) 前置检查：虚拟环境、.env、node_modules、MySQL 端口、端口占用；
      2) 在**独立窗口**分别启动后端（FastAPI，8000）与前端（Vite，5173），
         窗口内可直接看到运行日志，关闭窗口即停止对应服务；
      3) 轮询等待两个服务就绪，打印访问地址与默认账号，可选自动打开浏览器。

    停止（-Stop）：按端口 8000 / 5173 找到监听进程并结束（仅限 python/node，
    避免误杀其它程序；-WhatIf 只打印不执行）。

    脚本本身不做依赖安装：缺少环境时给出明确命令后退出，避免在本机静默跑几分钟安装。

.PARAMETER NoBrowser
    启动完成后不自动打开浏览器。

.PARAMETER Stop
    停止服务（等价于运行 stop.bat）。

.PARAMETER DryRun
    配合 -Stop 使用：只列出将被结束的进程，不实际结束。

.EXAMPLE
    .\start.bat
.EXAMPLE
    .\start.bat -NoBrowser
.EXAMPLE
    .\stop.bat
.EXAMPLE
    .\stop.bat -DryRun
#>
[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$Stop,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

# ---------------- 路径与常量 ----------------
$Root        = $PSScriptRoot
$BackendDir  = Join-Path $Root 'backend'
$FrontendDir = Join-Path $Root 'frontend'
$PythonExe   = Join-Path $BackendDir '.venv\Scripts\python.exe'
$EnvFile     = Join-Path $BackendDir '.env'
$EnvExample  = Join-Path $BackendDir '.env.example'
$BackendPort  = 8000
$FrontendPort = 5173
$FrontendUrl = "http://localhost:$FrontendPort"
$BackendDocs = "http://localhost:$BackendPort/docs"
$HealthUrl   = "http://127.0.0.1:$BackendPort/health"

# ---------------- 输出助手 ----------------
function Write-Title($text) { Write-Host ''; Write-Host "=== $text ===" -ForegroundColor Cyan }
function Write-Ok($text)    { Write-Host "  [OK]   $text" -ForegroundColor Green }
function Write-Warn2($text) { Write-Host "  [警告] $text" -ForegroundColor Yellow }
function Write-Err($text)   { Write-Host "  [错误] $text" -ForegroundColor Red }
function Write-Info($text)  { Write-Host "  $text" -ForegroundColor Gray }

# ---------------- 工具函数 ----------------
function Test-TcpPort {
    param([int]$Port, [string]$Target = '127.0.0.1', [int]$TimeoutMs = 500)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($Target, $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne($TimeoutMs) -and $client.Connected) {
            $client.EndConnect($iar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Get-PortOwnerProcess {
    param([int]$Port)
    $pids = @()
    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop
        $pids = @($conns | Select-Object -ExpandProperty OwningProcess -Unique)
    } catch {
        # 回退方案：解析 netstat（老系统无 Get-NetTCPConnection 时）
        $lines = & netstat -ano -p tcp 2>$null | Select-String -Pattern ":$Port\s+.*LISTENING\s+(\d+)"
        foreach ($m in $lines) {
            if ($m.Matches.Count -gt 0) { $pids += [int]$m.Matches[0].Groups[1].Value }
        }
        $pids = @($pids | Sort-Object -Unique)
    }
    foreach ($procId in $pids) {
        $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($p) {
            [pscustomobject]@{ Id = $p.Id; Name = $p.ProcessName; Path = $p.Path }
        }
    }
}

function Wait-HttpReady {
    param([string]$Url, [int]$TimeoutSec = 90)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { return $true }
        } catch {
            Start-Sleep -Milliseconds 800
        }
    }
    return $false
}

# 查找由本脚本启动的 cmd 窗口：沿进程祖先链向上查找，
# 只有 cmd.exe 且命令行确实是本脚本启动用的命令时才认定为可关闭，避免误关用户自己的终端。
# 注意：必须在结束监听进程**之前**调用（进程一旦结束就查不到祖先链了）。
$script:LaunchPattern = 'uvicorn app\.main:app|npm run dev'
function Get-LauncherWindowId {
    param([int]$ChildProcessId)
    $current = $ChildProcessId
    for ($depth = 0; $depth -lt 4; $depth++) {
        $ci = Get-CimInstance Win32_Process -Filter "ProcessId=$current" -ErrorAction SilentlyContinue
        if (-not $ci) { return $null }
        $parentId = [int]$ci.ParentProcessId
        if ($parentId -le 0) { return $null }
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$parentId" -ErrorAction SilentlyContinue
        if (-not $parent) { return $null }
        if ($parent.Name -eq 'cmd.exe' -and $parent.CommandLine -match $script:LaunchPattern) {
            return $parentId
        }
        $current = $parentId
    }
    return $null
}

# ---------------- 停止模式 ----------------
function Invoke-StopServices {
    Write-Title '停止前后端服务'
    $targets = @(
        @{ Port = $FrontendPort; Label = '前端 Vite' },
        @{ Port = $BackendPort;  Label = '后端 FastAPI' }
    )
    $killed = 0
    foreach ($t in $targets) {
        $owners = @(Get-PortOwnerProcess -Port $t.Port)
        if ($owners.Count -eq 0) {
            Write-Info "$($t.Label)（端口 $($t.Port)）：未在运行"
            continue
        }
        foreach ($o in $owners) {
            $safe = $o.Name -in @('python', 'pythonw', 'node', 'nodejs')
            if (-not $safe) {
                Write-Warn2 "端口 $($t.Port) 被 $($o.Name)（PID $($o.Id)）占用，不是本项目的服务，已跳过"
                continue
            }
            if ($DryRun) {
                $windowId = Get-LauncherWindowId -ChildProcessId $o.Id
                $windowNote = if ($windowId) { "，并会关闭其启动窗口（cmd PID $windowId）" } else { '' }
                Write-Info "[DryRun] 将结束 $($t.Label)：$($o.Name) PID $($o.Id)$windowNote"
            } else {
                # 先取祖先窗口（结束进程后就查不到了），再结束进程，最后关窗口
                $windowId = Get-LauncherWindowId -ChildProcessId $o.Id
                Stop-Process -Id $o.Id -Force -ErrorAction SilentlyContinue
                Write-Ok "已停止 $($t.Label)：$($o.Name) PID $($o.Id)"
                if ($windowId) {
                    Stop-Process -Id $windowId -Force -ErrorAction SilentlyContinue
                    Write-Info "并已关闭其启动窗口（cmd PID $windowId）"
                }
                $killed++
            }
        }
    }
    if (-not $DryRun) {
        Start-Sleep -Milliseconds 500
        foreach ($t in $targets) {
            if (Test-TcpPort -Port $t.Port) {
                Write-Warn2 "$($t.Label)（端口 $($t.Port)）仍在监听，可能正在退出或由其它程序占用"
            }
        }
        if ($killed -eq 0) { Write-Info '没有需要停止的进程' }
    }
}

# ---------------- 前置检查 ----------------
function Test-Prerequisites {
    Write-Title '前置检查'
    $failed = $false

    if (-not (Test-Path $PythonExe)) {
        Write-Err "未找到虚拟环境解释器：$PythonExe"
        Write-Info '首次使用请执行：'
        Write-Info "  cd `"$BackendDir`""
        Write-Info '  python -m venv .venv'
        Write-Info '  .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
        $failed = $true
    } else {
        Write-Ok '后端虚拟环境就绪（backend\.venv）'
    }

    if (-not (Test-Path $EnvFile)) {
        if (Test-Path $EnvExample) {
            Write-Warn2 '未找到 backend\.env，已从 .env.example 复制一份，请填写数据库与 LLM 配置'
            Copy-Item $EnvExample $EnvFile
        } else {
            Write-Err '未找到 backend\.env 且没有 .env.example，无法启动'
            $failed = $true
        }
    } else {
        Write-Ok '后端配置就绪（backend\.env）'
    }

    if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
        Write-Err '前端依赖未安装（frontend\node_modules 缺失）'
        Write-Info '请执行：'
        Write-Info "  cd `"$FrontendDir`""
        Write-Info '  npm install'
        $failed = $true
    } else {
        Write-Ok '前端依赖就绪（frontend\node_modules）'
    }

    if (Test-TcpPort -Port 3306) {
        Write-Ok 'MySQL 端口 3306 可连接'
    } else {
        Write-Warn2 '本机 3306 端口未监听：若数据库不在本机请忽略；否则请先启动 MySQL'
    }

    return (-not $failed)
}

# ---------------- 启动 ----------------
function Start-Services {
    Write-Title '启动服务'

    $backendRunning  = Test-TcpPort -Port $BackendPort
    $frontendRunning = Test-TcpPort -Port $FrontendPort

    if ($backendRunning) {
        Write-Warn2 "端口 $BackendPort 已被占用：跳过启动后端（若为本项目旧进程，可先运行 stop.bat）"
    } else {
        $backendCmd = "`"$PythonExe`" -m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort"
        Start-Process -FilePath 'cmd.exe' -ArgumentList '/k', $backendCmd -WorkingDirectory $BackendDir | Out-Null
        Write-Ok "后端已启动（新窗口）：$backendCmd"
    }

    if ($frontendRunning) {
        Write-Warn2 "端口 $FrontendPort 已被占用：跳过启动前端"
    } else {
        $frontendCmd = "npm run dev -- --port $FrontendPort --host 127.0.0.1"
        Start-Process -FilePath 'cmd.exe' -ArgumentList '/k', $frontendCmd -WorkingDirectory $FrontendDir | Out-Null
        Write-Ok "前端已启动（新窗口）：$frontendCmd"
    }

    Write-Title '等待服务就绪'
    if ($backendRunning) {
        Write-Info '后端：复用已有进程'
    } else {
        Write-Host -NoNewline '  后端健康检查 '
        if (Wait-HttpReady -Url $HealthUrl -TimeoutSec 90) { Write-Host '就绪' -ForegroundColor Green }
        else { Write-Host '超时' -ForegroundColor Red; Write-Warn2 "请查看后端窗口的报错（常见原因：MySQL 未启动 / .env 配置错误）" }
    }
    if ($frontendRunning) {
        Write-Info '前端：复用已有进程'
    } else {
        Write-Host -NoNewline '  前端页面     '
        if (Wait-HttpReady -Url $FrontendUrl -TimeoutSec 90) { Write-Host '就绪' -ForegroundColor Green }
        else { Write-Host '超时' -ForegroundColor Red; Write-Warn2 '请查看前端窗口的报错（常见原因：依赖缺失 / 端口被占用）' }
    }
}

# ---------------- 汇总 ----------------
function Write-Summary {
    $backendOk  = Test-TcpPort -Port $BackendPort
    $frontendOk = Test-TcpPort -Port $FrontendPort

    Write-Host ''
    Write-Host ('=' * 64) -ForegroundColor Cyan
    Write-Host ' 红军长征足迹数字展系统' -ForegroundColor Cyan
    Write-Host ('=' * 64) -ForegroundColor Cyan
    $frontendMark = if ($frontendOk) { '[已就绪]' } else { '[未就绪]' }
    $backendMark  = if ($backendOk) { '[已就绪]' } else { '[未就绪]' }
    Write-Host "  前端（数字展）  $frontendMark  $FrontendUrl" -ForegroundColor White
    Write-Host "  后端 API 文档   $backendMark  $BackendDocs" -ForegroundColor White
    Write-Host "  健康检查                   http://127.0.0.1:$BackendPort/health" -ForegroundColor Gray
    Write-Host ''
    Write-Host '  默认账号：admin / Admin@123456（管理员）；teacher / Admin@123456（讲师）' -ForegroundColor Gray
    Write-Host '  ⚠ 上线前请修改默认密码，并替换 backend\.env 中的 SECRET_KEY' -ForegroundColor Yellow
    Write-Host ''
    Write-Host '  服务在独立窗口运行（可查看日志）；关闭窗口即停止，或运行：' -ForegroundColor Gray
    Write-Host '      stop.bat' -ForegroundColor Gray
    Write-Host ('=' * 64) -ForegroundColor Cyan

    if (-not $NoBrowser -and $frontendOk) {
        Write-Info '正在打开浏览器…'
        Start-Process $FrontendUrl | Out-Null
    } elseif (-not $NoBrowser -and -not $frontendOk) {
        Write-Warn2 '前端未就绪，跳过自动打开浏览器'
    }
}

# ---------------- 主流程 ----------------
if ($Stop) {
    Invoke-StopServices
    exit 0
}

Write-Host ''
Write-Host '红军长征足迹数字展系统 · 一键启动' -ForegroundColor Cyan
Write-Info "项目根目录：$Root"

if (-not (Test-Prerequisites)) {
    Write-Host ''
    Write-Err '前置检查未通过，已中止启动。'
    exit 1
}

Start-Services
Write-Summary
exit 0
