# 系统架构与测试边界

## 1. 原始终端（来源：用户上传的 STM32F103C8T6-V2.0 工程）

- 主控：STM32F103C8T6。
- 传感器：DHT11，原驱动注释标注温度 0~50℃、湿度 20~90%RH。
- 显示：OLED，工程使用 I2C。
- 通信：BC20 NB-IoT，STM32 USART2 115200 baud。
- GNSS：BC20 输出 NMEA RMC 报文。
- 数据上报：原工程 `NET/device/BC20.c` 使用 TCP Socket，目标端口为 1001。
- Keil 工程实际编译 `NET/device/BC20.c`；`HARDWARE/BC20/BC20.c` 是另一份未在当前 `.uvprojx` 主编译组中引用的实现。

## 2. 本仓库的无硬件验证链路

```text
Python terminal simulator
        | TCP / ASCII key-value frame
        v
TCP stream decoder -> protocol validator -> SQLite service
        | HTTP / JSON
        v
REST API -> Requests + Pytest automated tests
```

Python 模拟终端发送与补丁固件相同的帧格式。它不会模拟真实 DHT11 电气时序、BC20 射频链路、SIM 卡入网或 GNSS 天线性能。

## 3. TCP 帧格式

```text
latitude=34.341568&longitude=108.939770&TEMP=4&HUMI=65&ID=12&number=CC_001&key=demo-device-key&end=1
```

- ASCII 文本；`&end=1` 是帧结束标记。
- TCP 是字节流；服务端不能把一次 `recv()` 等同于一条消息。
- 接收端使用累积缓冲区支持拆包和粘包，单帧最大 512 字节。
- 无定位时 latitude 和 longitude 同时为空。
- `ID` 是 32 位包序号；原始固件没有持久化序号，重启后可能从 0 重新开始，因此不能单独作为全局幂等键。
- `number` 是应用层设备编号，不使用 IMSI 作为公开标识。
- `key` 是演示/受控网络共享密钥；服务端验证后在历史记录中脱敏，不保存明文密钥。生产系统必须改为每设备密钥和安全传输。

## 4. REST API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | 健康检查 |
| POST | `/api/login` | 用户登录并获取 Bearer Token |
| POST | `/api/logout` | 使 Token 失效 |
| GET | `/api/dashboard` | 设备与预警汇总 |
| GET | `/api/devices` | 设备列表 |
| GET | `/api/devices/{id}/history?limit=100` | 历史数据 |
| PUT | `/api/devices/{id}/threshold` | 修改温湿度阈值 |
| GET | `/api/alarms` | 预警列表 |
| PUT | `/api/alarms/{id}/ack` | 确认预警 |

默认阈值 2~8℃、40~80%RH 仅用于演示，不代表冷链行业标准。请按业务需求配置。

## 5. 重要限制

1. 当前项目采用接收时间作为服务端记录时间；原始 STM32 数据帧没有可靠采样时间戳。
2. TCP 接收成功和 BC20 返回 `OK` 不等于业务数据已经持久化确认；当前协议没有服务端 ACK。
3. 没有实现 STM32 Flash 离线队列、跨重启持久化序号和断网补传。
4. BC20 `AT+QISEND` 继续沿用原工程的 inline 命令格式，但不同固件版本可能不同，必须对照实际 BC20 AT 手册确认。
5. 本地 TCP/HTTP 示例没有 TLS，仅适用于 localhost 或隔离测试网络，不要直接暴露公网。
