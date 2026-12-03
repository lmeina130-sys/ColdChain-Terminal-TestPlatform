# 自动化测试执行记录

执行日期：2026-12-03

## 1. Python 自动化测试

命令：

```bash
pytest -q --junitxml=reports/junit.xml
```

结果：**41 passed, 0 failed**。

覆盖范围：协议字段及数值校验、TCP 拆包/粘包、多个设备并发连接、设备包号重启复用、BC20 AT 命令模拟、QISEND 到 TCP 转发、登录鉴权、设备/历史查询、阈值设置、温度/湿度预警、重复预警去重、预警确认与恢复、设备离线与恢复、设备密钥脱敏。

## 2. C 主机侧单元测试

命令：

```bash
cmake -S firmware/host_core -B firmware/host_core/build -DCMAKE_BUILD_TYPE=Release
cmake --build firmware/host_core/build --parallel
ctest --test-dir firmware/host_core/build --output-on-failure
```

结果：**1/1 CTest target passed**。测试程序在 Release 构建下显式启用断言，覆盖 DHT11 校验和/范围、RMC checksum、RMC 定位状态、南纬西经、非法坐标、数据帧组包和缓冲区长度检查。

## 3. 手工端到端冒烟验证

启动本地 TCP + HTTP 服务，使用 Python 模拟终端向 TCP 端口发送 2 帧；随后通过登录接口获取 Token，并调用设备列表和历史数据 API。

结果：**通过**。两条模拟数据可通过 HTTP API 查询，说明本地模拟器 TCP -> 服务端解析 -> SQLite -> REST API 链路可运行。

## 4. 静态配置检查

- Python 模块编译检查：通过。
- Keil `.uvprojx` XML 解析：通过。
- Keil 工程引用的源文件路径检查：全部存在。
- JMeter `.jmx` XML 解析：通过。
- Postman Collection JSON 解析：通过。
- `pyproject.toml` TOML 解析：通过。

## 5. 尚未验证

- Keil ARMCC 5.06 固件完整编译、链接及烧录。
- STM32 实板运行、DHT11 实际时序/精度、OLED 显示。
- BC20 实际固件版本的 AT 指令语法、SIM/APN、NB-IoT 入网、真实 TCP 网络及 GNSS 天线性能。
- BC20 AT 模拟器的真实 USB-UART/pyserial 串口模式（当前没有硬件/串口适配器）。
- JMeter 实际负载执行及性能指标；没有生成 TPS、P95/P99 或错误率数据。
- Android APK 编译、Appium UI 自动化。

因此，当前通过结果只覆盖 Python/C 主机侧逻辑和本地模拟链路，不等同于真实硬件或生产环境验收。
