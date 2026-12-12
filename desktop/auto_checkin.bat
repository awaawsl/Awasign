@echo off
chcp 65001 >nul
setlocal
title 米游社 & 森空岛 自动签到
set "SELF_BAT=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $raw=[System.IO.File]::ReadAllText($env:SELF_BAT,[System.Text.Encoding]::UTF8); $m='#==='+'PS_START==='; $i=$raw.IndexOf($m); if($i -ge 0){ & ([scriptblock]::Create($raw.Substring($i))) }"
set "EXIT_CODE=%errorlevel%"
echo.
pause
exit /b %EXIT_CODE%
#===PS_START===
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ScriptDir = Split-Path -Parent $env:SELF_BAT
$ConfigPath = Join-Path $ScriptDir "config.json"

$MYS_APP_VERSION = "2.71.1"
$MYS_SALT_WEB = "jEpJb9rRARU2rXDA9qYbZ3selxkuct9a"
$MYS_BINDING_URL = "https://api-takumi.mihoyo.com/binding/api/getUserGameRolesByCookie"

$MYS_GAMES = [ordered]@{
    genshin  = @{ name = "原神"; game_biz = "hk4e_cn"; sign_game = "hk4e"; act_id = "e202311201442471"; api_base = "https://api-takumi.mihoyo.com/event/luna/hk4e" }
    starrail = @{ name = "崩坏：星穹铁道"; game_biz = "hkrpg_cn"; sign_game = "hkrpg"; act_id = "e202304121516551"; api_base = "https://api-takumi.mihoyo.com/event/luna/hkrpg" }
    zzz      = @{ name = "绝区零"; game_biz = "nap_cn"; sign_game = "zzz"; act_id = "e202406242138391"; api_base = "https://api-takumi.mihoyo.com/event/luna/zzz" }
    bh3      = @{ name = "崩坏3"; game_biz = "bh3_cn"; sign_game = "bh3"; act_id = "e202306201626331"; api_base = "https://api-takumi.mihoyo.com/event/luna/bh3" }
    nxx      = @{ name = "未定事件簿"; game_biz = "nxx_cn"; sign_game = "nxx"; act_id = "e202202251749321"; api_base = "https://api-takumi.mihoyo.com/event/luna/nxx" }
    bh2      = @{ name = "崩坏学园2"; game_biz = "bh2_cn"; sign_game = "bh2"; act_id = "e202203291431091"; api_base = "https://api-takumi.mihoyo.com/event/luna/bh2" }
}

$SKLAND_APP_CODE = "4ca99fa6b56cc2ba"
$SKLAND_UA = "Skland/1.21.0 (com.hypergryph.skland; build:102100065; Android 33; ) Okhttp/4.11.0"
$SKLAND_OAUTH_URL = "https://as.hypergryph.com/user/oauth2/v2/grant"
$SKLAND_CRED_URL = "https://zonai.skland.com/web/v1/user/auth/generate_cred_by_code"
$SKLAND_BINDING_URL = "https://zonai.skland.com/api/v1/game/player/binding"
$SKLAND_ARKNIGHTS_URL = "https://zonai.skland.com/api/v1/game/attendance"
$SKLAND_ENDFIELD_URL = "https://zonai.skland.com/api/v1/game/endfield/attendance"

function Write-Log([string]$Level, [string]$Msg) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Write-Host "$ts [$Level] $Msg"
}

function Mask-Uid([string]$Uid) {
    if ([string]::IsNullOrEmpty($Uid) -or $Uid.Length -le 4) { return "****" }
    return $Uid.Substring(0, 2) + ("*" * ($Uid.Length - 4)) + $Uid.Substring($Uid.Length - 2)
}

function Get-Md5Hex([string]$Text) {
    $md5 = [System.Security.Cryptography.MD5]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
        $hash = $md5.ComputeHash($bytes)
        return ([BitConverter]::ToString($hash) -replace '-', '').ToLowerInvariant()
    } finally {
        $md5.Dispose()
    }
}

function Get-HmacSha256Hex([string]$Key, [string]$Message) {
    $hmac = [System.Security.Cryptography.HMACSHA256]::new([System.Text.Encoding]::UTF8.GetBytes($Key))
    try {
        $hash = $hmac.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($Message))
        return ([BitConverter]::ToString($hash) -replace '-', '').ToLowerInvariant()
    } finally {
        $hmac.Dispose()
    }
}

function Get-StableDeviceId([string]$Seed) {
    $h = Get-Md5Hex $Seed
    return "{0}-{1}-{2}-{3}-{4}" -f $h.Substring(0,8), $h.Substring(8,4), $h.Substring(12,4), $h.Substring(16,4), $h.Substring(20,12)
}

function Get-UnixTime([int]$Offset = 0) {
    return [int][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + $Offset
}

function Invoke-HttpJson {
    param(
        [string]$Method,
        [string]$Url,
        [hashtable]$Headers = @{},
        [string]$RawBody = $null,
        [int]$Retries = 3
    )
    $lastErr = $null
    for ($attempt = 1; $attempt -le $Retries; $attempt++) {
        try {
            $params = @{
                Method          = $Method
                Uri             = $Url
                Headers         = $Headers
                TimeoutSec      = 20
                UseBasicParsing = $true
            }
            if ($null -ne $RawBody) {
                $params.Body = [System.Text.Encoding]::UTF8.GetBytes($RawBody)
                if (-not $Headers.ContainsKey("Content-Type")) {
                    $params.ContentType = "application/json; charset=utf-8"
                }
            }
            $resp = Invoke-WebRequest @params
            $text = $resp.Content
            if ($text -is [byte[]]) {
                $text = [System.Text.Encoding]::UTF8.GetString($text)
            }
            if ([string]::IsNullOrWhiteSpace($text)) { return @{} }
            return ($text | ConvertFrom-Json)
        } catch [System.Net.WebException] {
            $errBody = ""
            if ($_.Exception.Response) {
                try {
                    $reader = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream(), [System.Text.Encoding]::UTF8)
                    $errBody = $reader.ReadToEnd()
                    $reader.Close()
                    if (-not [string]::IsNullOrWhiteSpace($errBody)) {
                        return ($errBody | ConvertFrom-Json)
                    }
                } catch {}
            }
            $lastErr = $_.Exception.Message
        } catch {
            $lastErr = $_.Exception.Message
        }
        if ($attempt -lt $Retries) {
            $waitSec = [Math]::Min([Math]::Pow(2, $attempt), 8)
            Write-Log "WARN" "请求失败（第 $attempt/$Retries 次），$waitSec 秒后重试：$lastErr"
            Start-Sleep -Seconds $waitSec
        }
    }
    throw "请求最终失败 ($Url): $lastErr"
}

function New-Result([string]$Platform, [string]$Account, [string]$Game, [string]$Role, [string]$Status, [string]$Detail) {
    $icon = switch ($Status) {
        "成功" { "[成功]" }
        "已签到" { "[已签]" }
        "风控/验证码" { "[风控]" }
        default { "[失败]" }
    }
    return [PSCustomObject]@{
        Status = $Status
        Line   = "$icon [$Platform][$Account] $Game ($Role): $Status - $Detail"
    }
}

function Test-IsPlaceholder([string]$Val) {
    return [string]::IsNullOrWhiteSpace($Val) -or ($Val -like "*在此粘贴*")
}

# =============================================================================
# 首次运行自动生成 config.json 并用记事本打开
# =============================================================================
if (-not (Test-Path -LiteralPath $ConfigPath)) {
    $template = @'
{
  "mihoyo": {
    "enabled": true,
    "games": ["genshin", "starrail", "zzz", "bh3", "nxx"],
    "act_id_overrides": {},
    "accounts": [
      {
        "name": "米游社主号",
        "cookie": "在此粘贴你的米游社 Cookie（包含 cookie_token_v2 / account_id_v2 等字段）"
      }
    ]
  },
  "skland": {
    "enabled": true,
    "games": ["arknights", "endfield"],
    "accounts": [
      {
        "name": "森空岛主号",
        "token": "在此粘贴鹰角通行证 token（或直接粘贴 /account/info/hg 页面完整 JSON）"
      }
    ]
  },
  "notify": {
    "serverchan_key": "",
    "pushplus_token": "",
    "bark_url": "",
    "webhook_url": ""
  }
}
'@
    [System.IO.File]::WriteAllText($ConfigPath, $template, [System.Text.UTF8Encoding]::new($false))
    Write-Log "INFO" "首次运行，已自动生成配置文件：$ConfigPath"
    Write-Log "INFO" "请在弹出的记事本中填入 Cookie / Token 并保存，然后重新双击本脚本即可开始签到。"
    Start-Process notepad.exe -ArgumentList "`"$ConfigPath`""
    exit 0
}

$cfg = [System.IO.File]::ReadAllText($ConfigPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
$allResults = New-Object System.Collections.Generic.List[object]

# =============================================================================
# 米游社签到
# =============================================================================
function Get-MysDs {
    $t = [string](Get-UnixTime)
    $chars = "abcdefghijklmnopqrstuvwxyz0123456789"
    $r = -join (1..6 | ForEach-Object { $chars[(Get-Random -Minimum 0 -Maximum $chars.Length)] })
    $c = Get-Md5Hex "salt=$MYS_SALT_WEB&t=$t&r=$r"
    return "$t,$r,$c"
}

function Get-MysHeaders([string]$Cookie, [string]$DeviceId, [string]$SignGame = "") {
    $h = @{
        "User-Agent"        = "Mozilla/5.0 (Linux; Android 13; Mi 13 Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 miHoYoBBS/$MYS_APP_VERSION"
        "Accept"            = "application/json, text/plain, */*"
        "Origin"            = "https://act.mihoyo.com"
        "Referer"           = "https://act.mihoyo.com/"
        "Cookie"            = $Cookie
        "x-rpc-app_version" = $MYS_APP_VERSION
        "x-rpc-client_type" = "5"
        "x-rpc-device_id"   = $DeviceId
        "DS"                = (Get-MysDs)
    }
    if (-not [string]::IsNullOrEmpty($SignGame)) {
        $h["x-rpc-signgame"] = $SignGame
    }
    return $h
}

if ($cfg.mihoyo -and $cfg.mihoyo.enabled) {
    $enabledGames = if ($cfg.mihoyo.games) { @($cfg.mihoyo.games) } else { @($MYS_GAMES.Keys) }
    foreach ($acc in @($cfg.mihoyo.accounts)) {
        if (Test-IsPlaceholder $acc.cookie) { continue }
        $accName = if ($acc.name) { [string]$acc.name } else { "米游社账号" }
        $cookie = ([string]$acc.cookie).Trim()
        $deviceId = Get-StableDeviceId $cookie
        Write-Log "INFO" "开始执行米游社签到：$accName"

        foreach ($gKey in $enabledGames) {
            if (-not $MYS_GAMES.Contains($gKey)) { continue }
            $g = $MYS_GAMES[$gKey]
            $actId = $g.act_id
            if ($cfg.mihoyo.act_id_overrides -and $cfg.mihoyo.act_id_overrides.PSObject.Properties[$gKey]) {
                $actId = [string]$cfg.mihoyo.act_id_overrides.$gKey
            }

            try {
                $roleResp = Invoke-HttpJson -Method "GET" -Url "$MYS_BINDING_URL?game_biz=$($g.game_biz)" -Headers (Get-MysHeaders $cookie $deviceId)
                if ($roleResp.retcode -ne 0) {
                    throw "获取角色失败 (retcode=$($roleResp.retcode)): $($roleResp.message)"
                }
                $roles = @($roleResp.data.list)
            } catch {
                $allResults.Add((New-Result "米游社" $accName $g.name "-" "失败" $_.Exception.Message))
                continue
            }

            if ($roles.Count -eq 0) { continue }

            $awards = @()
            try {
                $homeResp = Invoke-HttpJson -Method "GET" -Url "$($g.api_base)/home?act_id=$actId" -Headers (Get-MysHeaders $cookie $deviceId $g.sign_game)
                if ($homeResp.retcode -eq 0 -and $homeResp.data.awards) {
                    $awards = @($homeResp.data.awards)
                }
            } catch {}

            foreach ($role in $roles) {
                $uid = [string]$role.game_uid
                $nick = if ($role.nickname) { [string]$role.nickname } else { "未知角色" }
                $region = [string]$role.region
                $regionName = if ($role.region_name) { [string]$role.region_name } else { $region }
                $roleLabel = "$nick / $regionName / $(Mask-Uid $uid)"

                try {
                    $infoUrl = "$($g.api_base)/info?act_id=$actId&region=$region&uid=$uid"
                    $infoResp = Invoke-HttpJson -Method "GET" -Url $infoUrl -Headers (Get-MysHeaders $cookie $deviceId $g.sign_game)
                    if ($infoResp.retcode -ne 0) {
                        throw "查询签到状态失败 (retcode=$($infoResp.retcode)): $($infoResp.message)"
                    }
                    $totalDays = [int]$infoResp.data.total_sign_day
                    if ($infoResp.data.is_sign) {
                        $awardDesc = ""
                        if ($totalDays -gt 0 -and $totalDays -le $awards.Count) {
                            $a = $awards[$totalDays - 1]
                            $awardDesc = "，今日奖励：$($a.name) x$($a.cnt)"
                        }
                        $allResults.Add((New-Result "米游社" $accName $g.name $roleLabel "已签到" "本月累计签到 $totalDays 天$awardDesc"))
                        continue
                    }

                    Start-Sleep -Milliseconds (Get-Random -Minimum 1000 -Maximum 2200)
                    $bodyJson = ([ordered]@{ act_id = $actId; region = $region; uid = $uid } | ConvertTo-Json -Compress)
                    $signResp = Invoke-HttpJson -Method "POST" -Url "$($g.api_base)/sign" -Headers (Get-MysHeaders $cookie $deviceId $g.sign_game) -RawBody $bodyJson
                    if ($signResp.retcode -eq -5003) {
                        $allResults.Add((New-Result "米游社" $accName $g.name $roleLabel "已签到" "今日已完成签到"))
                    } elseif ($signResp.retcode -eq 0) {
                        $riskCode = if ($signResp.data -and $signResp.data.risk_code) { [int]$signResp.data.risk_code } else { 0 }
                        $isRisk = if ($signResp.data -and $signResp.data.is_risk) { [bool]$signResp.data.is_risk } else { $false }
                        if ($isRisk -or $riskCode -ne 0) {
                            $allResults.Add((New-Result "米游社" $accName $g.name $roleLabel "风控/验证码" "触发验证码 (risk_code=$riskCode)，请在米游社 App 手动签到一次解除"))
                        } else {
                            $newDays = $totalDays + 1
                            $awardDesc = ""
                            if ($newDays -gt 0 -and $newDays -le $awards.Count) {
                                $a = $awards[$newDays - 1]
                                $awardDesc = "，今日奖励：$($a.name) x$($a.cnt)"
                            }
                            $allResults.Add((New-Result "米游社" $accName $g.name $roleLabel "成功" "本月累计签到 $newDays 天$awardDesc"))
                        }
                    } else {
                        $allResults.Add((New-Result "米游社" $accName $g.name $roleLabel "失败" "retcode=$($signResp.retcode), msg=$($signResp.message)"))
                    }
                } catch {
                    $allResults.Add((New-Result "米游社" $accName $g.name $roleLabel "失败" $_.Exception.Message))
                }
            }
        }
    }
}

# =============================================================================
# 森空岛签到
# =============================================================================
function Extract-SklandToken([string]$Raw) {
    $t = $Raw.Trim()
    if ($t.StartsWith("{")) {
        try {
            $obj = $t | ConvertFrom-Json
            if ($obj.data -and $obj.data.content) { return [string]$obj.data.content }
        } catch {}
    }
    return $t
}

function Get-SklandSignedHeaders {
    param(
        [string]$Url,
        [string]$Method,
        [string]$Cred,
        [string]$SignToken,
        [string]$Did,
        [string]$BodyStr = "",
        [string]$Platform = "1",
        [hashtable]$ExtraHeaders = @{}
    )
    $uri = [System.Uri]$Url
    $path = $uri.AbsolutePath
    $payload = if ($Method.ToUpper() -eq "GET") { $uri.Query.TrimStart("?") } else { $BodyStr }
    $ts = [string](Get-UnixTime -Offset -2)
    $headerCa = [ordered]@{
        platform  = $Platform
        timestamp = $ts
        dId       = $Did
        vName     = "1.0.0"
    }
    $headerCaStr = ($headerCa | ConvertTo-Json -Compress)
    $raw = "$path$payload$ts$headerCaStr"
    $hmacHex = Get-HmacSha256Hex $SignToken $raw
    $sign = Get-Md5Hex $hmacHex

    $headers = @{
        "User-Agent" = $SKLAND_UA
        "cred"       = $Cred
        "sign"       = $sign
        "platform"   = $Platform
        "timestamp"  = $ts
        "dId"        = $Did
        "vName"      = "1.0.0"
    }
    foreach ($k in $ExtraHeaders.Keys) {
        $headers[$k] = $ExtraHeaders[$k]
    }
    return $headers
}

if ($cfg.skland -and $cfg.skland.enabled) {
    $skGames = if ($cfg.skland.games) { @($cfg.skland.games) } else { @("arknights", "endfield") }
    foreach ($acc in @($cfg.skland.accounts)) {
        if (Test-IsPlaceholder $acc.token) { continue }
        $accName = if ($acc.name) { [string]$acc.name } else { "森空岛账号" }
        $token = Extract-SklandToken ([string]$acc.token)
        $did = [guid]::NewGuid().ToString()
        Write-Log "INFO" "开始执行森空岛签到：$accName"

        try {
            $grantBody = ([ordered]@{ appCode = $SKLAND_APP_CODE; token = $token; type = 0 } | ConvertTo-Json -Compress)
            $grantResp = Invoke-HttpJson -Method "POST" -Url $SKLAND_OAUTH_URL -Headers @{ "User-Agent" = $SKLAND_UA } -RawBody $grantBody
            if ($grantResp.status -ne 0) { throw "获取 OAuth2 授权码失败: $($grantResp.msg)" }
            $grantCode = [string]$grantResp.data.code

            $credBody = ([ordered]@{ code = $grantCode; kind = 1 } | ConvertTo-Json -Compress)
            $credResp = Invoke-HttpJson -Method "POST" -Url $SKLAND_CRED_URL -Headers @{ "User-Agent" = $SKLAND_UA; "dId" = $did; "platform" = "1"; "vName" = "1.0.0" } -RawBody $credBody
            if ($credResp.code -ne 0) { throw "换取森空岛 cred 失败: $($credResp.message)" }
            $cred = [string]$credResp.data.cred
            $signToken = [string]$credResp.data.token

            $bindHeaders = Get-SklandSignedHeaders -Url $SKLAND_BINDING_URL -Method "GET" -Cred $cred -SignToken $signToken -Did $did
            $bindResp = Invoke-HttpJson -Method "GET" -Url $SKLAND_BINDING_URL -Headers $bindHeaders
            if ($bindResp.code -ne 0) { throw "获取绑定角色失败: $($bindResp.message)" }
            $apps = @($bindResp.data.list)
        } catch {
            $allResults.Add((New-Result "森空岛" $accName "全部游戏" "-" "失败" $_.Exception.Message))
            continue
        }

        foreach ($app in $apps) {
            $appCode = [string]$app.appCode
            if ($skGames -notcontains $appCode) { continue }
            foreach ($item in @($app.bindingList)) {
                Start-Sleep -Milliseconds (Get-Random -Minimum 800 -Maximum 1600)
                if ($appCode -eq "arknights") {
                    $uid = [string]$item.uid
                    $nick = if ($item.nickName) { [string]$item.nickName } else { "博士" }
                    $channel = if ($item.channelName) { [string]$item.channelName } else { "官服" }
                    $gameId = if ($item.gameId) { [string]$item.gameId } elseif ($item.channelMasterId) { [string]$item.channelMasterId } else { "1" }
                    $roleLabel = "$nick / $channel / $(Mask-Uid $uid)"
                    try {
                        $bodyStr = ([ordered]@{ gameId = $gameId; uid = $uid } | ConvertTo-Json -Compress)
                        $h = Get-SklandSignedHeaders -Url $SKLAND_ARKNIGHTS_URL -Method "POST" -Cred $cred -SignToken $signToken -Did $did -BodyStr $bodyStr
                        $resp = Invoke-HttpJson -Method "POST" -Url $SKLAND_ARKNIGHTS_URL -Headers $h -RawBody $bodyStr
                        if ($resp.code -eq 0) {
                            $awardList = @()
                            foreach ($a in @($resp.data.awards)) {
                                $awardList += "$($a.resource.name) x$($a.count)"
                            }
                            $detail = if ($awardList.Count -gt 0) { "获得奖励：" + ($awardList -join "、") } else { "签到成功" }
                            $allResults.Add((New-Result "森空岛" $accName "明日方舟" $roleLabel "成功" $detail))
                        } elseif ($resp.code -eq 10001 -or ([string]$resp.message) -like "*重复*" -or ([string]$resp.message) -like "*已签到*") {
                            $allResults.Add((New-Result "森空岛" $accName "明日方舟" $roleLabel "已签到" ([string]$resp.message)))
                        } else {
                            $allResults.Add((New-Result "森空岛" $accName "明日方舟" $roleLabel "失败" "code=$($resp.code), msg=$($resp.message)"))
                        }
                    } catch {
                        $allResults.Add((New-Result "森空岛" $accName "明日方舟" $roleLabel "失败" $_.Exception.Message))
                    }
                } elseif ($appCode -eq "endfield") {
                    $subRoles = if ($item.roles) { @($item.roles) } else { @($item) }
                    foreach ($r in $subRoles) {
                        $roleId = if ($r.roleId) { [string]$r.roleId } else { [string]$r.uid }
                        $serverId = if ($r.serverId) { [string]$r.serverId } elseif ($r.channelMasterId) { [string]$r.channelMasterId } else { "1" }
                        $nick = if ($r.nickName) { [string]$r.nickName } elseif ($r.nickname) { [string]$r.nickname } else { "管理员" }
                        $serverName = if ($r.serverName) { [string]$r.serverName } elseif ($r.channelName) { [string]$r.channelName } else { "官服" }
                        $roleLabel = "$nick / $serverName / $(Mask-Uid $roleId)"
                        try {
                            $h = Get-SklandSignedHeaders -Url $SKLAND_ENDFIELD_URL -Method "POST" -Cred $cred -SignToken $signToken -Did $did -BodyStr "" -Platform "3" -ExtraHeaders @{ "sk-game-role" = "3_${roleId}_${serverId}" }
                            $resp = Invoke-HttpJson -Method "POST" -Url $SKLAND_ENDFIELD_URL -Headers $h -RawBody ""
                            if ($resp.code -eq 0) {
                                $allResults.Add((New-Result "森空岛" $accName "明日方舟：终末地" $roleLabel "成功" "签到成功"))
                            } elseif ($resp.code -eq 10001 -or ([string]$resp.message) -like "*重复*" -or ([string]$resp.message) -like "*已签到*") {
                                $allResults.Add((New-Result "森空岛" $accName "明日方舟：终末地" $roleLabel "已签到" ([string]$resp.message)))
                            } else {
                                $allResults.Add((New-Result "森空岛" $accName "明日方舟：终末地" $roleLabel "失败" "code=$($resp.code), msg=$($resp.message)"))
                            }
                        } catch {
                            $allResults.Add((New-Result "森空岛" $accName "明日方舟：终末地" $roleLabel "失败" $_.Exception.Message))
                        }
                    }
                }
            }
        }
    }
}

# =============================================================================
# 汇总输出与可选推送
# =============================================================================
if ($allResults.Count -eq 0) {
    Write-Log "WARN" "未检测到有效账号，请检查 $ConfigPath 中是否已填入真实 Cookie / Token。"
    exit 1
}

$report = ($allResults | ForEach-Object { $_.Line }) -join "`n"
Write-Host ""
Write-Host "================ 签到结果汇总 ================"
Write-Host $report
Write-Host "=============================================="

$okCnt = @($allResults | Where-Object { $_.Status -in @("成功", "已签到") }).Count
$failCnt = $allResults.Count - $okCnt
$title = "每日签到完成：成功/已签 $okCnt，异常 $failCnt"

if ($cfg.notify) {
    $n = $cfg.notify
    if (-not [string]::IsNullOrWhiteSpace($n.serverchan_key)) {
        try { Invoke-HttpJson -Method "POST" -Url "https://sctapi.ftqq.com/$($n.serverchan_key).send" -RawBody (@{ title = $title; desp = $report } | ConvertTo-Json -Compress) | Out-Null } catch {}
    }
    if (-not [string]::IsNullOrWhiteSpace($n.pushplus_token)) {
        try { Invoke-HttpJson -Method "POST" -Url "https://www.pushplus.plus/send" -RawBody (@{ token = $n.pushplus_token; title = $title; content = $report; template = "txt" } | ConvertTo-Json -Compress) | Out-Null } catch {}
    }
    if (-not [string]::IsNullOrWhiteSpace($n.bark_url)) {
        try { Invoke-HttpJson -Method "POST" -Url ($n.bark_url.TrimEnd("/")) -RawBody (@{ title = $title; body = $report } | ConvertTo-Json -Compress) | Out-Null } catch {}
    }
    if (-not [string]::IsNullOrWhiteSpace($n.webhook_url)) {
        $wUrl = [string]$n.webhook_url
        $textMsg = "$title`n$report"
        $payload = if ($wUrl -like "*feishu.cn*" -or $wUrl -like "*larksuite.com*") {
            @{ msg_type = "text"; content = @{ text = $textMsg } }
        } elseif ($wUrl -like "*discord.com/api/webhooks*") {
            @{ content = $textMsg }
        } else {
            @{ msgtype = "text"; text = @{ content = $textMsg } }
        }
        try { Invoke-HttpJson -Method "POST" -Url $wUrl -RawBody ($payload | ConvertTo-Json -Depth 4 -Compress) | Out-Null } catch {}
    }
}

if ($failCnt -gt 0) { exit 2 }
exit 0
