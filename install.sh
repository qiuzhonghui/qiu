#!/usr/bin/env bash
set -euo pipefail

APP_NAME="armbian-serial-tool"
INSTALL_DIR="/opt/${APP_NAME}"
VENV_DIR="${INSTALL_DIR}/.venv"
SERVICE_NAME="armbian-serial-web.service"
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"
PIP_DEFAULT_TIMEOUT="${PIP_DEFAULT_TIMEOUT:-180}"
PIP_RETRIES="${PIP_RETRIES:-6}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "请使用 root 或 sudo 运行安装脚本，例如: sudo bash install.sh"
  exit 1
fi

TARGET_USER="${SUDO_USER:-root}"
TARGET_GROUP="$(id -gn "${TARGET_USER}")"
TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
TARGET_SHELL="$(getent passwd "${TARGET_USER}" | cut -d: -f7)"

if [[ -z "${TARGET_HOME}" ]]; then
  echo "无法确定目标用户家目录: ${TARGET_USER}"
  exit 1
fi

case "$(basename "${TARGET_SHELL}")" in
  zsh)
    RC_FILE="${TARGET_HOME}/.zshrc"
    ;;
  *)
    RC_FILE="${TARGET_HOME}/.bashrc"
    ;;
esac

log() {
  echo
  echo "[${APP_NAME}] $1"
}

pip_install() {
  "${VENV_DIR}/bin/python" -m pip install \
    --default-timeout "${PIP_DEFAULT_TIMEOUT}" \
    --retries "${PIP_RETRIES}" \
    --index-url "${PIP_INDEX_URL}" \
    "$@"
}

copy_project() {
  log "复制项目文件到 ${INSTALL_DIR}"
  python3 - "${PROJECT_ROOT}" "${INSTALL_DIR}" <<'PY'
from pathlib import Path
import shutil
import sys

source = Path(sys.argv[1]).resolve()
target = Path(sys.argv[2]).resolve()

if target.exists():
    shutil.rmtree(target)

target.mkdir(parents=True, exist_ok=True)

copy_items = [
    "armbian_serial_tool",
    "serial_tool.py",
    "pyproject.toml",
    "requirements.txt",
    "README.md",
]

for item in copy_items:
    src = source / item
    dst = target / item
    if src.is_dir():
        shutil.copytree(
            src,
            dst,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )
    else:
        shutil.copy2(src, dst)
PY
}

install_system_packages() {
  if command -v apt-get >/dev/null 2>&1; then
    log "安装系统依赖"
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y python3 python3-venv
  else
    log "未检测到 apt-get，跳过系统依赖安装，请确认系统已具备 python3 与 python3-venv"
  fi
}

install_python_env() {
  log "创建虚拟环境并安装程序"
  python3 -m venv "${VENV_DIR}"
  echo "使用 PyPI 镜像: ${PIP_INDEX_URL}"
  echo "pip 超时设置: ${PIP_DEFAULT_TIMEOUT} 秒，重试次数: ${PIP_RETRIES}"
  pip_install "${INSTALL_DIR}"
}

ensure_serial_access() {
  if getent group dialout >/dev/null 2>&1; then
    if id -nG "${TARGET_USER}" | tr ' ' '\n' | grep -qx "dialout"; then
      log "用户 ${TARGET_USER} 已在 dialout 组中"
    else
      log "将用户 ${TARGET_USER} 加入 dialout 组，以便访问串口设备"
      usermod -aG dialout "${TARGET_USER}"
      echo "提示: 需要重新登录一次，新的组权限才会生效。"
    fi
  fi
}

write_alias() {
  log "为 ${TARGET_USER} 写入 CLI alias 到 ${RC_FILE}"
  mkdir -p "$(dirname "${RC_FILE}")"
  touch "${RC_FILE}"

  python3 - "${RC_FILE}" "${VENV_DIR}" <<'PY'
from pathlib import Path
import sys

rc_file = Path(sys.argv[1])
venv_dir = sys.argv[2]
start_marker = "# >>> armbian-serial-tool >>>"
end_marker = "# <<< armbian-serial-tool <<<"
block = "\n".join(
    [
        start_marker,
        f"alias serial-cli='{venv_dir}/bin/serial-tool cli'",
        end_marker,
        "",
    ]
)

content = rc_file.read_text(encoding="utf-8") if rc_file.exists() else ""
if start_marker in content and end_marker in content:
    prefix = content.split(start_marker, 1)[0]
    suffix = content.split(end_marker, 1)[1].lstrip("\n")
    new_content = prefix.rstrip() + "\n\n" + block + suffix
else:
    separator = "\n" if content and not content.endswith("\n") else ""
    new_content = content + separator + ("\n" if content.strip() else "") + block

rc_file.write_text(new_content, encoding="utf-8")
PY

  chown "${TARGET_USER}:${TARGET_GROUP}" "${RC_FILE}"
}

register_web_service() {
  if ! command -v systemctl >/dev/null 2>&1; then
    echo "当前系统未提供 systemctl，跳过 Web 服务注册。"
    return
  fi

  log "写入 systemd 服务 ${SERVICE_NAME}"
  cat >"/etc/systemd/system/${SERVICE_NAME}" <<EOF
[Unit]
Description=Armbian USB Serial Web Tool
After=network.target

[Service]
Type=simple
User=${TARGET_USER}
Group=${TARGET_GROUP}
WorkingDirectory=${INSTALL_DIR}
Environment=HOME=${TARGET_HOME}
Environment=PYTHONUNBUFFERED=1
ExecStart=${VENV_DIR}/bin/serial-tool web --host 0.0.0.0 --port 8765
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

  systemctl daemon-reload
  systemctl enable --now "${SERVICE_NAME}"
  echo "Web 服务已启用并启动。"
  echo "查看状态: systemctl status ${SERVICE_NAME}"
  echo "访问地址: http://设备IP:8765/"
}

main() {
  install_system_packages
  copy_project
  install_python_env
  ensure_serial_access
  write_alias

  echo
  read -r -p "是否将 Web 版注册为 systemd 系统任务并设置开机自启？[y/N]: " register_web
  case "${register_web}" in
    y|Y|yes|YES)
      register_web_service
      ;;
    *)
      echo "已跳过 Web 服务注册。"
      ;;
  esac

  echo
  echo "安装完成。"
  echo "CLI alias: serial-cli"
  echo "手动启动 Web: ${VENV_DIR}/bin/serial-tool web --host 0.0.0.0 --port 8765"
  echo "配置文件默认位置: ${TARGET_HOME}/.config/armbian-serial-tool/config.json"
  echo
  echo "请重新打开终端，或执行以下命令让 alias 立即生效:"
  echo "source ${RC_FILE}"
}

main "$@"
