# RP2040 M2 台架固件（V3.1）

本目录交付 **WP-B1/B2/B3/B4/B5 的工程起点及可测试核心**，未完成板卡烧录或硬件验收。保持 V3.1 五开关默认语义，不开放实机重映射。硬件连接以 [D-14 台架 BOM](../hardware/BENCH_BOM_WIRING.md) 为唯一接线依据。

## 本机不依赖 SDK 的回归

```sh
sh scripts/test_firmware.sh
```

C11 核心覆盖去抖、INVALID、上电状态、一次性重启武装、逻辑关机、并发拒绝、时间回绕、红色语义与限幅；wire 测试覆盖命令、JSON 帧、请求/会话匹配、错误帧。它们只属于 software_simulation。

## Pico SDK 目标构建（CI 构建，实板待烧录）

准备 Pico SDK **2.1.1**（递归初始化 TinyUSB 子模块）、CMake、Ninja、ARM GCC/newlib。仓库 CI 使用这些依赖。SDK 2.1.1 的 host pioasm 在 Ubuntu 26.04 / GCC 15 出现缺失 stdint 头文件编译错误；CI 固定 Ubuntu 24.04（不改变目标固件）。

```sh
cmake -S firmware -B firmware/build -G Ninja -DPICO_SDK_PATH=/path/to/pico-sdk -DDBX_BENCH_LED_ENABLE=OFF
cmake --build firmware/build
```

输出 `carefree_box.uf2`。仿真修订后的安全版本与 LED 启用版本均通过 [CI 52780385375](https://github.com/NopantsNobra/carefree-box/actions/runs/52780385375)。从该 Actions 下载 `carefree-box-safe-bench-uf2`（按保留期有效），**旧版 UF2 不再使用**；LED 启用版编译验证但不发布烧录产物。 [构建证据](../evidence/verification-pico-target-build.json)。首次烧录只允许 **安全版**（LED_EN 低、MIC_OK 低）；用 Pico 板载 Micro-USB 在 BOOTSEL 模式烧录，然后从 Windows 设备管理器查看 COM 口和 USB iSerial。协议 device_id 为 `dbx-<Pico iSerial>`（大小写按固件报告）。首次先连主机默认不执行模式；见 host_agent/README.md。

- SW1 按 D-14 三路高有效：GP2 U、GP16 M、GP3 D（均板端下拉，NKK 公共端 3V3），全低或多高 INVALID；SW2–5 GP4/5 … GP10/11 接地 COM，两掷独立上拉。GP17 MIC_HEARTBEAT 固定低。GP12 PIO WS2812B-V5/W（16MHz、20周期/bit，T0H=312.5ns、T1H/T1L=625ns；[仿真](../hardware/simulation/README.md)），GP13 LED_EN（**非反相、默认关闭的负载开关使能**，绝不可接 5V PMOS 裸栅），GP14 MIC_OK，GP15 MIC_EN_SENSE。
- CDC DBX-JSONL-1：USB 枚举后 DTR 连通，发送 boot + snapshot，快照 1Hz 即心跳；不自动执行上电差异。用户拨动发送任务，接收与当前 boot/request/capability/revision 匹配的 result.deliver 后才发 result.applied；未知/部分/失败点亮错误，6s 未收到结果为未知。断连不重放。
- 安全版 RGB 物理电源不启用，麦克风物理使能永远关闭；M2 光效只验证开关/任务的目标语义，不代表实际断麦。只有在 PRE_PCB 电源构架审查、限流供电、到货验收通过后，才用 `-DDBX_BENCH_LED_ENABLE=ON` 编译台架 LED 版。USB 未配置或挂起时禁用 LED。
- 实机仍需验证：CDC 插拔/休眠、WS2812 波形与亮度/上电电流、两份 Windows 真机测量、麦克风 VDD/时钟/数据反灌和音频枚举。当前没有 UAC 音频实现。
- USB VID/PID 借用 TinyUSB **开发示例**，不能用于对外发布或量产。USB 描述符申报 500mA，不证明实际端口供电能力或合规。

不允许为了让板子亮而取消上限、把裸 PMOS 接 GPIO 或直接将 470µF 接在 VBUS。真实电路只在独立评审及低压限流台架通过后接入。
