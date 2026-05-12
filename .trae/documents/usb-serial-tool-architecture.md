## 1. 架构设计
```mermaid
flowchart LR
    A["CLI 入口"] --> B["统一应用服务层"]
    C["Web UI"] --> D["FastAPI Web 服务"]
    D --> B
    B --> E["串口设备发现服务"]
    B --> F["配置仓储服务"]
    B --> G["串口会话服务"]
    E --> H["pyudev / serial.tools.list_ports"]
    F --> I["本地 JSON 配置文件"]
    G --> J["pyserial"]
    D --> K["WebSocket 实时终端与事件推送"]
```

## 2. 技术说明
- 前端：原生 HTML + 现代 CSS + 原生 JavaScript，通过 FastAPI 静态资源与 WebSocket 提供页面交互
- 后端：Python 3 + FastAPI + Uvicorn
- CLI：Python `prompt_toolkit` 或标准终端输入输出，复用同一套应用服务
- 串口能力：`pyserial`
- 设备检测：`pyudev` 监听 udev 事件，必要时回退到周期性扫描
- 配置存储：本地 JSON 文件，默认放在用户主目录下的配置目录中
- 初始化方式：`venv` + `pip`

## 3. 路由定义
| 路由 | 用途 |
|------|------|
| `/` | Web 首页，展示设备列表与配置编辑入口 |
| `/terminal/{device_id}` | Web 串口终端页 |
| `/api/devices` | 获取当前检测到的串口设备及配置合并结果 |
| `/api/devices/{device_id}/config` | 更新设备别名与串口参数 |
| `/api/devices/{device_id}/connect` | 建立 Web 侧串口会话 |
| `/api/devices/{device_id}/disconnect` | 断开 Web 侧串口会话 |
| `/ws/events` | 推送设备新增、移除、配置变更等事件 |
| `/ws/terminal/{session_id}` | Web 终端读写串口会话 |

## 4. API 定义
```ts
type SerialDevice = {
  id: string
  path: string
  displayName: string
  alias?: string
  manufacturer?: string
  product?: string
  serialNumber?: string
  vid?: string
  pid?: string
  hwid?: string
  savedConfig?: SerialConfig
  isConnected: boolean
}

type SerialConfig = {
  baudrate: number
  bytesize: 5 | 6 | 7 | 8
  parity: "N" | "E" | "O" | "M" | "S"
  stopbits: 1 | 1.5 | 2
  xonxoff: boolean
  rtscts: boolean
  dsrdtr: boolean
  timeout: number
  alias?: string
}

type UpdateConfigRequest = {
  alias?: string
  config: SerialConfig
}

type CreateSessionResponse = {
  sessionId: string
  deviceId: string
}
```

## 5. 服务端架构图
```mermaid
flowchart TD
    A["FastAPI Router"] --> B["SerialAppService"]
    B --> C["DeviceRegistry"]
    B --> D["ConfigRepository"]
    B --> E["SerialSessionManager"]
    C --> F["UdevWatcher"]
    C --> G["PortScanner"]
    E --> H["PySerialTransport"]
    D --> I["JSON Config Store"]
```

## 6. 数据模型
### 6.1 数据模型定义
```mermaid
erDiagram
    DEVICE_CONFIG {
        string match_key
        string alias
        int baudrate
        int bytesize
        string parity
        float stopbits
        boolean xonxoff
        boolean rtscts
        boolean dsrdtr
        float timeout
        string serial_number
        string vid
        string pid
        string last_path
        string updated_at
    }
```

### 6.2 数据定义语言
配置采用 JSON 存储，示例结构如下：

```json
{
  "version": 1,
  "devices": [
    {
      "match_key": "usb:1a86:7523:abc123",
      "serial_number": "abc123",
      "vid": "1a86",
      "pid": "7523",
      "last_path": "/dev/ttyUSB0",
      "alias": "调试串口",
      "config": {
        "baudrate": 115200,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "xonxoff": false,
        "rtscts": false,
        "dsrdtr": false,
        "timeout": 0.1
      },
      "updated_at": "2026-05-12T00:00:00Z"
    }
  ]
}
```

## 7. 实现要点
- 核心业务封装为 Python 包，CLI 与 Web 入口仅负责交互层，避免两套状态逻辑
- 设备标识优先级为 `serial_number > vid/pid + location > device path`，兼顾稳定性与兜底能力
- 设备事件通过发布订阅机制广播给 CLI 刷新循环和 WebSocket 客户端
- Web 终端采用单设备单会话限制，避免多个前端同时抢占同一串口
- CLI 会话提供明确退出热键，例如 `Ctrl+]`，并在会话结束后释放串口句柄
- 服务默认监听本机地址，可通过启动参数切换到 `0.0.0.0` 供局域网访问
