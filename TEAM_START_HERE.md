# 团队开始说明

这是一份供 8 人团队共同使用的起始代码，不包含任何本机密钥、数据库密码、模型权重、
`node_modules` 或构建产物。

## 当前已经具备

- 原项目的 Vue、FastAPI、OpenClaw、Crazyflie Bridge 和 Copilot 页面；
- `POST /api/posture/publish`、`GET /api/posture/current`、`WS /api/posture`；
- `POST /api/copilot/mission`、`GET /api/copilot/mission/status`、
  `WS /api/copilot/mission`；
- 只运行 dry-run 的 5 点分段观察任务状态机；
- 可重复发布姿态状态的 `mock_monitor.py`；
- 姿态持续时间和提醒冷却规则；
- Copilot 页面中的姿态和任务状态区域；
- 姿态规则单元测试。

## 有意留给成员完成

- B1：真实 AI-Deck 输入和备用 MJPEG 回放；
- B2：YOLO11n-pose 推理；
- B3：关键点指标和 10 秒个人校准；
- B4：真实推理结果与提醒状态机集成；
- A1：OpenClaw Skill 的自然语言任务规则；
- A2：真实航点执行器和完整飞行保护；
- A3：接口认证、故障处理和集成测试；
- A4：任务控制、语音提醒和页面交互完善。

真实飞行模式当前会返回 `real_mode_not_enabled`，这是有意的安全默认值。

## 第一次本地启动

### 1. 后端配置

```powershell
Copy-Item server/config.team.example.json server/config.json
```

### 2. 安装并启动后端

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r server/requirements.txt
cd server
uvicorn app.main:app --reload --port 8000
```

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

### 3. 发布模拟姿态

在第二个终端运行：

```powershell
.\.venv\Scripts\Activate.ps1
python extension/posture_guardian/mock_monitor.py --loop
```

### 4. 启动 dry-run 分段任务

```powershell
python extension/copilot/copilot_ctl.py mission start
python extension/copilot/copilot_ctl.py status
python extension/copilot/copilot_ctl.py posture
```

### 5. 启动前端

```powershell
cd client
Copy-Item config.example.json config.json
npm install
npm run dev
```

访问：`http://localhost:5173/copilot`

## 运行测试

```powershell
python -m unittest discover extension/posture_guardian/tests
python -m compileall server/app extension/copilot extension/posture_guardian
cd client
npm run build
```

## 组长初始化 Git

先确保当前目录是解压后的项目根目录：

```powershell
git init
git branch -M main
git add .
git status
```

检查 `git status`，确认没有以下内容：

- `client/config.json`；
- `server/config.json`；
- `.venv`；
- `node_modules`；
- OpenClaw token、API key 或数据库密码；
- 私人测试录像；
- `*.pt` 模型权重。

检查无误后创建第一次提交：

```powershell
git commit -m "chore: initialize posture copilot team starter"
git switch -c integration
```

在 GitHub、Gitee 或学校 GitLab 创建空仓库，不要勾选自动创建 README 或 `.gitignore`。
随后按远程仓库页面给出的地址执行：

```powershell
git remote add origin <远程仓库地址>
git push -u origin main
git push -u origin integration
```

## 成员分支

每位成员先拉取 `integration`，再创建自己的分支：

```powershell
git switch integration
git pull
git switch -c a1-openclaw
```

建议分支名：

```text
a1-openclaw
a2-mission
a3-fastapi
a4-frontend
b1-video
b2-yolo
b3-posture-rules
b4-reminder
```

所有成员向 `integration` 提交合并请求。只有当天集成测试通过后，组长才把
`integration` 合并到 `main`。

## 文件归属

| 成员 | 主要目录或文件 |
|---|---|
| A1 | `extension/copilot/` |
| A2 | `server/app/mission.py`、后续真实任务执行器 |
| A3 | `server/app/posture.py`、FastAPI 路由和测试 |
| A4 | `client/src/views/CopilotView.vue`、前端 composable 和 i18n |
| B1 | `extension/posture_guardian/` 中的视频输入和回放模块 |
| B2 | `extension/posture_guardian/posture_monitor.py` 的 YOLO 推理部分 |
| B3 | 指标、校准和 `posture_rules.py` |
| B4 | 提醒状态机、事件发布和 B 组集成 |

两个人需要修改同一文件时，由文件负责人统一修改，另一人通过接口或小型补丁提供内容。
