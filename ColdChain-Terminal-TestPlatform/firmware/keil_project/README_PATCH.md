# Keil 工程修正版说明

本目录是从用户提供的 `STM32F103C8T6-V2.0.zip` 清理构建产物后形成的副本。

## 已修改文件

- `USER/main.c`：启动时初始化 DHT11；读取失败不发送无效数据；提取 RMC 语句后调用独立解析模块；GNSS 无效时仍上报温湿度；使用设备编号/演示密钥；数据帧加入 `&end=1`；正确传递长度字符串；检查 BC20 阶段返回值。
- `USER/cc_protocol.c/.h`：新增可移植协议逻辑，负责 DHT11 范围校验、RMC 解析、坐标转换、数据帧组包。
- `HARDWARE/DHT11/dht11.c`：增加读 bit/byte 超时处理；校验和失败返回错误；失败时不更新输出参数；按原驱动注释范围做数值检查。
- `NET/device/BC20.c/.h`：将 TCP 建连和数据发送改为有界等待并返回状态；限制命令/数据长度；安全格式化；`Clear_Buffer` 修正格式串用法。
- `SYSTEM/usart2/usart2.c/.h`：串口接收缓冲区 NUL 终止，增加溢出标记；`u2_printf` 改用 `vsnprintf` 并拒绝截断发送。
- `USER/STM32F103.uvprojx`：新增 `cc_protocol.c` 编译单元。

## 烧录前必须配置

1. `USER/main.c` 中 `DEVICE_NUMBER` 和 `DEVICE_KEY`。
2. `NET/device/BC20.c` 中 `SERVERIP`（默认 `192.0.2.10` 是保留文档地址，不可路由）和 `SERVERPORT`。
3. 确认 BC20 固件版本支持原工程采用的 inline `AT+QISEND=<socket>,<length>,<data>` 形式；如不支持，需要按实际 AT 手册调整发送状态机。
4. 确认目标芯片、晶振、引脚、电源和串口电平。

## 验证状态

- 主机侧 GCC/CMake 对 `cc_protocol.c` 有单元测试，当前通过。
- Python TCP/API 自动化测试当前通过。
- 未使用 Keil ARMCC 编译本工程；未烧录或连接真实 STM32/BC20，因此固件修改仍需 Keil 编译和实板回归。
- `AT+QISEND` 命令返回成功不等于服务器业务层持久化 ACK；本固件未实现持久化离线队列和跨重启序列号。
