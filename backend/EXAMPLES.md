# 识别后端 API —— 示例请求

以下示例使用 PowerShell 的 `Invoke-RestMethod`，也可用 curl 替代。

## 1. 坐姿事件

### 发布

```powershell
$body = @{
    timestamp = (Get-Date).ToUniversalTime().ToString("o")
    state = "head_down"
    confidence = 0.88
    duration_s = 6.2
    requires_reminder = $true
    source_status = "live"
    metrics = @{}
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8000/api/posture/publish `
    -Method Post -Body $body -ContentType "application/json"
```

### 查询

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/posture/current
```

---

## 2. 跌倒事件

### 发布

```powershell
$body = @{
    timestamp = (Get-Date).ToUniversalTime().ToString("o")
    state = "prolonged_immobility"
    confidence = 0.91
    duration_s = 35.0
    requires_attention = $true
    source_status = "live"
    metrics = @{
        motion_score = 0.05
        body_angle_deg = 82.0
    }
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8000/api/recognition/fall/publish `
    -Method Post -Body $body -ContentType "application/json"
```

### 查询

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/recognition/fall/current
```

---

## 3. 手语事件

### 发布

```powershell
$body = @{
    timestamp = (Get-Date).ToUniversalTime().ToString("o")
    state = "recognized"
    gesture = "help"
    confidence = 0.93
    source_status = "live"
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8000/api/recognition/sign-language/publish `
    -Method Post -Body $body -ContentType "application/json"
```

注意：`translated_text` 可以不传，后端会根据 `gesture` 自动补齐中文译文。

### 查询

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/recognition/sign-language/current
```

---

## 4. 汇总查询（Copilot 用）

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/recognition/current
```

---

## curl 等价写法（Linux / Git Bash）

```bash
# 发布坐姿
curl -X POST http://127.0.0.1:8000/api/posture/publish \
  -H "Content-Type: application/json" \
  -d '{"timestamp":"2026-08-06T10:00:00Z","state":"head_down","confidence":0.88,"duration_s":6.2,"requires_reminder":true,"source_status":"live","metrics":{}}'

# 发布跌倒
curl -X POST http://127.0.0.1:8000/api/recognition/fall/publish \
  -H "Content-Type: application/json" \
  -d '{"timestamp":"2026-08-06T10:00:00Z","state":"prolonged_immobility","confidence":0.91,"duration_s":35.0,"requires_attention":true,"source_status":"live","metrics":{"motion_score":0.05,"body_angle_deg":82.0}}'

# 发布手语
curl -X POST http://127.0.0.1:8000/api/recognition/sign-language/publish \
  -H "Content-Type: application/json" \
  -d '{"timestamp":"2026-08-06T10:00:00Z","state":"recognized","gesture":"help","confidence":0.93,"source_status":"live"}'

# 查询汇总
curl http://127.0.0.1:8000/api/recognition/current
```

---

## 状态取值参考

| 模块 | 允许的 state 值 |
|------|----------------|
| posture | `normal`, `head_down`, `too_close`, `unknown` |
| fall | `upright`, `fall_detected`, `prolonged_immobility`, `unknown` |
| sign_language | `recognized`, `unrecognized` |

| 模块 | 允许的 gesture 值（仅手语） |
|------|--------------------------|
| sign_language | `hello`, `thanks`, `help`, `yes`, `no`, `stop`, `unknown` |

`source_status` 统一为：`live`, `offline`, `replay`

`confidence` 必须在 `0.0` 到 `1.0` 之间，超出范围返回 422。
