# ColdChain Terminal Test Platform

> 基于 STM32F103C8T6 + DHT11 + BC20 NB-IoT 冷链监测终端的固件修正版、通信协议模拟器与自动化测试平台。无硬件也能运行 Python/C 主机侧测试。

## 1. 项目定位

本仓库围绕真实 STM32 终端源码构建两条能力线：

1. **固件开发与可测试性改造**：保留原 Keil 工程，修复可从源码确认的问题，并把 RMC 解析、DHT11 校验和、数据帧组包抽取为可在 PC 上编译测试的 C 模块。
2. **软件测试开发平台**：使用 Python 模拟 STM32/BC20 上报帧，搭建 TCP 接收服务、SQLite 数据层和 REST API，再使用 Pytest/Requests 对协议、接口、业务状态和异常场景自动化验证。

这不是“真实硬件已验收”的声明。当前用户没有硬件设备，因此本仓库可验证的是主机侧 C 逻辑、TCP 字节流处理、服务端业务及 API；DHT11 电气时序、BC20 射频/AT 实际返回、Keil 固件构建和烧录仍需后续硬件环境验证。

## 2. 基于上传源码确认的原始配置

| 项目 | 原工程内容 |
|---|---|
| 主控 | STM32F103C8T6 |
| 温湿度 | DHT11 |
| 显示 | OLED |
| 无线模块 | BC20 NB-IoT |
| GNSS | BC20 输出 NMEA RMC |
| STM32 到 BC20 | USART2，115200 baud |
| GNSS 串口 | 通过 BC20 AT 指令读取 |
| 网络 | TCP Socket |
| Keil 实际使用的 BC20 源文件 | `NET/device/BC20.c` |

注意：原工程目录还存在 `HARDWARE/BC20/BC20.c`，但当前 `USER/STM32F103.uvprojx` 的网络设备组引用的是 `NET/device/BC20.c`。本仓库主要修正的是 Keil 当前编译路径中的文件。

## 3. 目录结构

```text
ColdChain-Terminal-TestPlatform/
├── firmware/
│   ├── keil_project/             # 清理后的原 Keil 工程 + 修正版源文件
│   │   ├── USER/main.c
│   │   ├── USER/cc_protocol.c/.h
│   │   ├── NET/device/BC20.c/.h
│   │   ├── HARDWARE/DHT11/dht11.c
│   │   └── USER/STM32F103.uvprojx
│   └── host_core/                # 可在 PC 上用 GCC/CMake 测试的纯 C 逻辑
│       ├── coldchain_core.c/.h
│       ├── CMakeLists.txt
│       └── tests/
├── src/coldchain_testkit/        # Python 服务、协议、TCP、终端/BC20 AT 模拟器
├── tests/                        # Pytest 单元/集成测试
├── performance/coldchain_api.jmx # JMeter 测试计划（未执行）
├── postman/                      # Postman API 测试集合
├── docs/                         # 架构、测试计划、用例、缺陷、简历边界
├── tools/                        # Windows/Linux 运行脚本
└── .github/workflows/             # GitHub Actions 自动测试
```

## 4. 环境要求

### Python 部分

- Python 3.10 或更高。
- 自动化测试依赖：Pytest、Requests。
- 可选：`allure-pytest`（生成 Allure 原始结果；生成 HTML 还需要安装 Allure CLI）。
- 可选：`pyserial`（让 BC20 AT 模拟器通过 PC 串口与外部 UART 设备交互；需要串口设备/虚拟串口环境）。

### C 主机侧测试

- GCC 或 Clang。
- CMake 3.16+。

### STM32 固件

- Keil MDK / ARMCC 5.06（原工程配置）或兼容工具链。
- 本执行环境未安装 Keil，因此未宣称固件编译通过。

## 5. 安装 Python 测试依赖

在项目根目录执行：

```bash
python -m venv .venv
```

Windows PowerShell：

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -e ".[test]"
```

Linux / macOS：

```bash
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[test]"
```

如果暂时不能联网安装依赖，且本机已经安装 pytest/requests，可直接运行：

```bash
# Windows PowerShell
$env:PYTHONPATH = "$PWD/src"
pytest -q

# Linux/macOS
PYTHONPATH=src pytest -q
```

## 6. 先运行自动化测试（无需硬件）

```bash
pytest -q
```

运行 C 主机侧测试：

```bash
cmake -S firmware/host_core -B firmware/host_core/build
cmake --build firmware/host_core/build --parallel
ctest --test-dir firmware/host_core/build --output-on-failure
```

一键运行：

```bash
# Linux/macOS
./tools/run_tests.sh

# Windows PowerShell
.\tools\run_tests.ps1
```

可选生成 Allure 原始测试结果（还需单独安装 Allure CLI 才能生成/浏览 HTML 报告）：

```bash
python -m pip install -e ".[report]"
pytest --alluredir=reports/allure-results
allure serve reports/allure-results
```

## 7. 启动被测服务并模拟终端

### 窗口 A：启动 TCP + HTTP 服务

```bash
# Linux/macOS
PYTHONPATH=src python -m coldchain_testkit.server
```

```powershell
# Windows PowerShell
$env:PYTHONPATH = "$PWD/src"
python -m coldchain_testkit.server
```

默认监听：

- TCP：`127.0.0.1:1001`，接收终端上报。
- HTTP：`http://127.0.0.1:8000`，提供 REST API。
- SQLite：`data/coldchain.db`。

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

预期：`{"ok": true}`。

### 窗口 B：模拟正常设备

```bash
coldchain-sim --device CC_001 --mode normal --interval 2
```

### 窗口 C：模拟温度/湿度异常设备

```bash
coldchain-sim --device CC_002 --mode alarm --interval 2
```

### 其他模拟场景

```bash
# BC20 AT 命令 REPL：模拟 AT、CGATT、CEREG、GNSS、QIOPEN、QISEND 响应
coldchain-bc20-emulator --scenario normal

# 没有 GNSS 定位，但继续上报温湿度
coldchain-sim --device CC_003 --mode no-gps

# 正常/异常周期切换
coldchain-sim --device CC_004 --mode cycle

# 将单帧拆成多次 TCP send，测试接收端重组
coldchain-sim --device CC_005 --mode normal --fragment --count 1
```

按 Ctrl+C 停止服务或模拟器。Python 终端模拟器走真实本机 TCP Socket，不会直接调用 HTTP ingest API。BC20 AT 模拟器可在命令行 REPL 中验证 AT 命令，也提供可选 PySerial 模式；没有硬件时可以运行 REPL 和自动化测试，串口模式需要 USB-UART/虚拟 COM 环境。

## 8. API 快速验证

```bash
# 登录
curl -X POST http://127.0.0.1:8000/api/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"coldchain123"}'
```

从响应复制 token：

```bash
curl http://127.0.0.1:8000/api/devices \
  -H 'Authorization: Bearer <TOKEN>'
```

Windows PowerShell 也可以使用：

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/login -ContentType 'application/json' -Body '{"username":"admin","password":"coldchain123"}'
$headers = @{ Authorization = "Bearer $($login.token)" }
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/devices -Headers $headers
```

更多接口见 `docs/ARCHITECTURE.md`。也可以导入 `postman/ColdChain_API.postman_collection.json` 运行手工接口测试；使用顺序见 `postman/README.md`。

## 9. BC20 AT 模拟器

`coldchain_testkit.bc20_emulator` 可模拟原固件中使用的 AT 命令响应：`AT`、`AT+CIMI`、`AT+CGATT?`、`AT+CEREG?`、`AT+QGNSSC?`、`AT+QGNSSRD="NMEA/RMC"`、`AT+QIOPEN` 和原工程采用的 inline `AT+QISEND` 形式。`QISEND` 可将帧转发到本地 TCP 接收服务，自动化用例已覆盖该链路。

如果未来拿到 STM32 开发板但没有 BC20 模块，可选用 USB-UART 连接 MCU 的 USART2（需核对电平、TX/RX 交叉、共地和波特率），并安装 `pip install -e ".[serial]"` 后运行：

```bash
coldchain-bc20-emulator --serial COM5 --baudrate 115200 --forward-host <电脑局域网IP> --forward-port 1001
```

这里的串口替代只模拟 AT 文本响应和 TCP 转发，不模拟真实 NB-IoT 射频、SIM 卡、运营商注册或 GNSS 天线性能。当前没有硬件，不需要执行串口模式。

## 10. C 逻辑测试说明

`firmware/host_core/coldchain_core.c` 中实现并测试：

- DHT11 5 字节校验和。
- DHT11 驱动注释范围检查（0~50℃、20~90%RH）。
- GNRMC/GPRMC 字段解析。
- NMEA checksum（存在 `*HH` 时校验；无 checksum 时按格式解析）。
- `ddmm.mmmm` / `dddmm.mmmm` 到十进制度转换，处理南纬/西经。
- TCP ASCII 帧安全组包、坐标和设备 token 校验、输出缓冲区长度检查。

同一 C 源文件被复制到 `firmware/keil_project/USER/cc_protocol.c` 并加入 Keil 工程。主机侧 GCC 测试通过不等于 ARMCC 固件构建通过。

## 11. 固件修正版使用注意

1. `firmware/keil_project/` 是从上传工程清理构建产物后得到的副本，不覆盖你的原始 zip。
2. `USER/main.c` 中 `DEVICE_NUMBER`、`DEVICE_KEY` 需要按设备修改；演示默认密钥与服务端默认 `demo-device-key` 一致，仅限本地测试。
3. `NET/device/BC20.c` 中 `SERVERIP` 默认 `192.0.2.10`（保留文档地址），必须替换为 BC20 所在 NB-IoT 网络实际可达的服务器地址。
4. 服务器监听 TCP 1001，防火墙/运营商 APN 必须允许访问。
5. `AT+QISEND` 仍沿用原始代码的 inline 形式 `AT+QISEND=<socket>,<length>,<data>`。不同 BC20 固件版本可能要求不同交互，烧录前必须对照你所用模块固件 AT 手册确认。
6. 模块返回 `OK` 只表示 AT 层命令被接受/返回成功，不是服务器业务 ACK。当前没有实现可靠的业务确认、Flash 离线队列、跨重启包序号持久化。
7. 原始固件中的 IMSI 不再作为公开设备号，使用 `DEVICE_NUMBER`。
8. DHT11 原驱动注释范围用于代码校验；这不代表它适用于所有冷链低温场景。

## 12. JMeter 性能测试

`performance/coldchain_api.jmx` 是一个登录后请求 dashboard 的基础计划。先启动服务，再使用 JMeter GUI 打开；或在命令行执行：

```bash
jmeter -n -t performance/coldchain_api.jmx -Jhost=127.0.0.1 -Jport=8000 -Jusers=10 -Jramp=5 -Jloops=10 -l reports/jmeter-results.jtl
```

当前没有在本执行环境运行 JMeter，因此没有填写 TPS、平均响应时间、P95/P99 或错误率。真实指标必须在你自己的目标环境执行后记录。

## 13. GitHub 发布前检查

- 使用演示 `DEVICE_KEY`，不要提交真实密钥、IMSI、手机号、SIM/APN 凭据或真实服务器地址。
- 不提交 `.db`、真实定位记录、J-Link 个人配置和本地构建产物。
- 补充原始第三方 STM32 库的许可证/来源说明。
- 推送命令见 `docs/GITHUB_PUBLISH.md`。

## 14. 已知限制

- 没有真实 STM32/BC20/DHT11 设备；未验证硬件时序、无线信号、SIM 注册和真实 GNSS。
- 未运行 Keil ARMCC 构建、未烧录固件。
- 未运行 Android APK 或 Appium UI 测试；本仓库重点是终端协议及软件测试开发平台。
- JMeter 计划已提供，但性能指标未执行。
- 默认 HTTP/TCP 为明文，仅限本地或隔离测试网。
- packet ID 重启后可能复用，服务端保留每次接收记录，不把该字段作为全局唯一键。
