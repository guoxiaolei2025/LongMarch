<#
.SYNOPSIS
    注册 / 取消注册「长征知识库每日爬取」Windows 计划任务（P3-11）。

.DESCRIPTION
    ⚠ 需要管理员权限：请在「以管理员身份运行」的 PowerShell 中执行本脚本。

    任务名称：LongMarch-DailyCrawl
    触发时间：每天 03:00
    执行动作：backend\scripts\daily_crawl.bat（内部用 .venv 解释器跑 crawl_once.py）

    执行爬取的是独立进程，与 FastAPI 服务无关；服务未启动也会正常抓取。

.PARAMETER Unregister
    删除已注册的任务（取消每日爬取）。

.PARAMETER Time
    触发时间，默认 "03:00"。

.EXAMPLE
    # 管理员 PowerShell 中注册（每天 03:00）
    powershell -ExecutionPolicy Bypass -File .\scripts\register_daily_crawl.ps1

.EXAMPLE
    # 先看看会做什么（不修改系统状态）
    powershell -ExecutionPolicy Bypass -File .\scripts\register_daily_crawl.ps1 -WhatIf

.EXAMPLE
    # 取消注册
    powershell -ExecutionPolicy Bypass -File .\scripts\register_daily_crawl.ps1 -Unregister

.EXAMPLE
    # 直接注册的等价命令（不使用本脚本时）
    schtasks /Create /TN "LongMarch-DailyCrawl" /TR "\"D:\ClawsWorkspace\Deepseek\LongMarch\backend\scripts\daily_crawl.bat\"" /SC DAILY /ST 03:00 /RL HIGHEST /F

.NOTES
    本仓库交付时未执行注册，也未修改任何系统状态；请在目标机器上按需执行。
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$Unregister,
    [string]$Time = "03:00",
    [string]$TaskName = "LongMarch-DailyCrawl"
)

$ErrorActionPreference = "Stop"

# 是否管理员权限
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    Write-Warning "未检测到管理员权限：注册/删除计划任务需要管理员权限，请以管理员身份重新运行 PowerShell。"
}

# 脚本位置 → backend\scripts\daily_crawl.bat
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$batPath = Join-Path $scriptDir "daily_crawl.bat"

if (-not (Test-Path $batPath)) {
    throw "未找到执行文件：$batPath"
}

if ($Unregister) {
    if ($PSCmdlet.ShouldProcess($TaskName, "删除计划任务")) {
        $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($null -eq $existing) {
            Write-Host "计划任务 $TaskName 不存在，无需删除。"
        } else {
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
            Write-Host "已删除计划任务：$TaskName"
        }
    }
    return
}

$action = New-ScheduledTaskAction -Execute $batPath
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Write-Host "将注册计划任务：$TaskName"
Write-Host "  执行文件：$batPath"
Write-Host "  触发时间：每天 $Time"

if ($PSCmdlet.ShouldProcess($TaskName, "注册每日计划任务（每天 $Time）")) {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
        -RunLevel Highest -Force | Out-Null
    Write-Host "注册完成。查看：Get-ScheduledTask -TaskName $TaskName"
    Write-Host "立即试跑：Start-ScheduledTask -TaskName $TaskName"
    Write-Host "取消注册：powershell -ExecutionPolicy Bypass -File .\scripts\register_daily_crawl.ps1 -Unregister"
}
