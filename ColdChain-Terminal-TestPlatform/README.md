# ColdChain Terminal Test Platform

> 基于 STM32F103C8T6 + DHT11 + BC20 NB-IoT 冷链监测终端自动化测试平台

## 1. 项目定位



1. **固件开发与可测试性改造**
2. **软件测试开发平台**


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


### C 主机侧测试

- GCC 或 Clang。
- CMake 3.16+。

### STM32 固件

- Keil MDK 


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


```bash
# Windows PowerShell
$env:PYTHONPATH = "$PWD/src"
pytest -q

# Linux/macOS
PYTHONPATH=src pytest -q
```

## 6. 运行自动化测试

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


```bash
python -m pip install -e ".[report]"
pytest --alluredir=reports/allure-results
allure serve reports/allure-results
```

## 7. 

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
- HTTP：`http://127.0.0.1:8000`
- SQLite：`data/coldchain.db`。

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

预期：`{"ok": true}`。

### 窗口 B

```bash
coldchain-sim --device CC_001 --mode normal --interval 2
```

### 窗口 C

```bash
coldchain-sim --device CC_002 --mode alarm --interval 2
```

### 其他模拟场景

```bash
# 
coldchain-bc20-emulator --scenario normal

# 
coldchain-sim --device CC_003 --mode no-gps

# 
coldchain-sim --device CC_004 --mode cycle

#
coldchain-sim --device CC_005 --mode normal --fragment --count 1
```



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

## 9. BC20

`coldchain_testkit.bc20_emulator` 可模拟原固件中使用的 AT 命令响应：`AT`、`AT+CIMI`、`AT+CGATT?`、`AT+CEREG?`、`AT+QGNSSC?`、`AT+QGNSSRD="NMEA/RMC"`、`AT+QIOPEN` 和原工程采用的 inline `AT+QISEND` 形式。`QISEND` 可将帧转发到本地 TCP 接收服务，自动化用例已覆盖该链路。


```bash



## 10. C 逻辑测试说明

`firmware/host_core/coldchain_core.c` 中实现并测试：

- DHT11 5 字节校验和。
- DHT11 驱动注释范围检查（0~50℃、20~90%RH）。
- GNRMC/GPRMC 字段解析。
- NMEA checksum（存在 `*HH` 时校验；无 checksum 时按格式解析）。
- `ddmm.mmmm` / `dddmm.mmmm` 到十进制度转换，处理南纬/西经。
- TCP ASCII 帧安全组包、坐标和设备 token 校验、输出缓冲区长度检查。

