# 发布到 GitHub

## 1. 仓库建议

仓库名：`ColdChain-Terminal-TestPlatform`

简介：`STM32/BC20 cold-chain terminal firmware adaptation, TCP simulator, and Python/C automated test platform.`

## 2. 发布前检查

- 检查 `firmware/keil_project/NET/device/BC20.c` 中服务器地址，默认 `192.0.2.10` 是文档保留地址，不能直接用于设备通信。
- 检查 `USER/main.c` 的 `DEVICE_NUMBER` 和 `DEVICE_KEY`，发布前使用演示值，不要提交真实密钥、IMSI、手机号、SIM 卡资料或私人服务器地址。
- 检查是否包含自己的 J-Link 配置、个人路径、IDE 用户状态和生成的二进制文件；本仓库已排除常见本地构建文件。
- STM32 标准外设库、启动文件及原始工程组件的许可证/来源应按实际来源补充说明。
- 不要上传真实设备定位数据或生产数据库。

## 3. 初始化并推送

在项目根目录执行：

```bash
git init
git add .
git status --short
git commit -m "Initial cold-chain terminal test platform"
git branch -M main
git remote add origin https://github.com/<YOUR_ACCOUNT>/ColdChain-Terminal-TestPlatform.git
git push -u origin main
```

先检查 `git status`，确认没有密钥、个人配置或真实数据，再执行 push。
