# Armbian USB 串口工具

一个面向 Armbian 的 USB 串口管理脚本，支持自动检测串口设备、保存设备别名与串口参数，并提供 CLI 与 Web 两种使用方式。

## 功能

- 自动发现 `/dev/ttyUSB*`、`/dev/ttyACM*` 等 USB 串口设备
- 根据序列号、VID/PID、路径自动匹配已保存配置
- 可修改设备自定义名称、波特率、数据位、校验位、停止位和流控参数
- CLI 全屏菜单支持直接选择设备并进入串口终端
- Web 服务支持实时设备列表、配置编辑和浏览器串口终端
- 热插拔后会自动刷新设备列表

## 安装

```bash
cd /workspace
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## 启动 CLI

```bash
serial-tool cli
```

或：

```bash
python3 serial_tool.py cli
```

## 启动 Web 服务

```bash
serial-tool web --host 0.0.0.0 --port 8765
```

或：

```bash
python3 serial_tool.py web --host 0.0.0.0 --port 8765
```

默认配置文件保存在 `~/.config/armbian-serial-tool/config.json`。
