# Armbian USB 串口工具

一个面向 Armbian 的 USB 串口管理脚本，支持自动检测串口设备、保存设备别名与串口参数，并提供 CLI 与 Web 两种使用方式。

## 功能

- 自动发现 `/dev/ttyUSB*`、`/dev/ttyACM*` 等 USB 串口设备
- 根据序列号、VID/PID、路径自动匹配已保存配置
- 可修改设备自定义名称、波特率、数据位、校验位、停止位和流控参数
- CLI 全屏菜单支持直接选择设备并进入串口终端
- Web 服务支持实时设备列表、配置编辑和浏览器串口终端
- 热插拔后会自动刷新设备列表

## 一键安装

推荐在 Armbian 设备上直接执行：

```bash
cd /path/to/armbian-serial-tool
sudo bash install.sh
```

安装脚本会自动完成以下工作：

- 安装 `python3` 与 `python3-venv`
- 将程序复制到 `/opt/armbian-serial-tool`
- 创建独立虚拟环境并安装程序
- 为当前用户写入 `serial-cli` alias
- 提示是否把 Web 版注册为 `systemd` 系统任务并开机自启
- 检查并尝试把当前用户加入 `dialout` 组，方便访问串口设备
- 默认使用清华 PyPI 镜像安装 Python 依赖，并增加超时与重试，降低弱网环境失败概率

安装完成后，请执行：

```bash
source ~/.bashrc
```

如果你使用的是 `zsh`，则执行：

```bash
source ~/.zshrc
```

## 手动安装

```bash
cd /workspace
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

如果网络较慢，建议显式指定镜像：

```bash
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -e '.[dev]'
```

## 启动 CLI

```bash
serial-tool cli
```

或：

```bash
python3 serial_tool.py cli
```

如果使用了一键安装脚本，也可以直接在任意目录执行：

```bash
serial-cli
```

`serial-cli` 是安装脚本写入到 shell 配置文件中的 alias，会直接打开 CLI 菜单界面。

## 启动 Web 服务

```bash
serial-tool web --host 0.0.0.0 --port 8765
```

或：

```bash
python3 serial_tool.py web --host 0.0.0.0 --port 8765
```

默认配置文件保存在 `~/.config/armbian-serial-tool/config.json`。

## 安装脚本中的 Web 系统任务

如果安装时选择将 Web 版注册为系统任务，安装脚本会创建：

- 服务名：`armbian-serial-web.service`
- 监听地址：`0.0.0.0:8765`

常用命令：

```bash
sudo systemctl status armbian-serial-web.service
sudo systemctl restart armbian-serial-web.service
sudo systemctl stop armbian-serial-web.service
sudo systemctl disable armbian-serial-web.service
```

浏览器访问：

```text
http://设备IP:8765/
```

## 使用说明

### CLI 使用

1. 在任意目录执行 `serial-cli`
2. 用方向键选择串口设备
3. 按 `Enter` 进入串口连接
4. 按 `a` 修改设备自定义名称
5. 按 `c` 修改波特率、数据位、校验位、停止位、流控等参数
6. 在串口会话中按 `Ctrl+]` 退出当前连接

### Web 使用

1. 启动 Web 服务，或在安装时启用 systemd 服务
2. 在浏览器访问 `http://设备IP:8765/`
3. 在首页查看自动检测到的 USB 串口设备
4. 点击“配置”修改设备名称和串口参数
5. 点击“连接”进入浏览器串口终端
6. 新插入设备后，列表会自动刷新并显示新设备

## 安装失败排查

如果安装时出现 `ReadTimeoutError`、`files.pythonhosted.org` 超时或下载卡住，通常是网络原因，不是程序本身错误。

可以直接重新运行安装脚本：

```bash
sudo bash install.sh
```

也可以手动指定镜像并延长超时时间：

```bash
sudo PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
     PIP_DEFAULT_TIMEOUT=300 \
     PIP_RETRIES=10 \
     bash install.sh
```

一键安装脚本新版本默认不会先升级 `pip`，因此比之前更不容易因为下载 `pip` 本身而失败。
