# 本地启动与演示

## 1. 首次安装

在项目根目录执行：

```powershell
python -m pip install -r server/requirements.txt
python -m pip install -r extension/posture_guardian/requirements.txt
Set-Location client
npm install
Set-Location ..
```

`server/config.json` 是本地配置文件，已被 Git 忽略。共享部署前必须替换其中的演示密钥。

## 2. 一键启动模拟演示

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start_demo.ps1
```

启动后访问：

```text
http://127.0.0.1:5173/copilot
```

模拟器会循环演示：正常坐姿、持续低头、恢复正常、跌倒、长时间低活动，以及“你好”“需要帮助”“停止”手势翻译。

## 3. 停止演示

```powershell
powershell -ExecutionPolicy Bypass -File scripts/stop_demo.ps1
```

## 4. 使用电脑摄像头

先启动后端和前端，再单独运行：

```powershell
python extension/posture_guardian/recognition_monitor.py --source 0 --preview --demo-thresholds
```

按 `Q` 或 `Esc` 关闭预览。

## 5. 使用视频文件

```powershell
python extension/posture_guardian/recognition_monitor.py `
  --source C:\path\recognition-demo.mp4 `
  --loop `
  --preview `
  --demo-thresholds
```

## 6. 单独查询后端

```powershell
python extension/copilot/copilot_ctl.py posture
python extension/copilot/copilot_ctl.py fall
python extension/copilot/copilot_ctl.py sign-language
python extension/copilot/copilot_ctl.py recognition
```

也可以访问：

```text
http://127.0.0.1:8000/api/health
http://127.0.0.1:8000/api/copilot/status
http://127.0.0.1:8000/docs
```

## 7. 无人机相关说明

当前版本不要求连接真实无人机。未来获得设备后，只需将无人机视频流URL传给 `--source`，或接入现有 MediaMTX 视频路径。飞行许可默认关闭，视觉识别不会直接发送飞行命令。
