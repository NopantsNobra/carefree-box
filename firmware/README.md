# RP2040 M2 台架固件（V3.1）

本目录交付 **WP-B1 至 B5 的可测试核心和 B6 合成音频开发版**，未完成板卡烧录或硬件验收。保持 V3.1 五开关默认语义，不开放实机重映射。硬件连接以 [D-14 台架 BOM](../hardware/BENCH_BOM_WIRING.md) 为唯一接线依据。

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

输出 `carefree_box.uf2`。[构建记录](https://github.com/NopantsNobra/carefree-box/actions/runs/52889128519) 覆盖安全、LED、合成音频三版。从 [main 最新绿色构建](https://github.com/NopantsNobra/carefree-box/actions/workflows/pre-pcb-checks.yml?query=branch%3Amain) 下载 `carefree-box-safe-bench-uf2`（按保留期有效），**旧版 UF2 不再使用**；LED 启用版编译验证但不发布烧录产物。 [构建证据](../evidence/verification-pico-target-build.json)。首次烧录只允许 **安全版**（LED_EN 低、MIC_OK 低）；用 Pico 板载 Micro-USB 在 BOOTSEL 模式烧录，然后从 Windows 设备管理器查看 COM 口和 USB iSerial。协议 device_id 为 `dbx-<Pico iSerial>`（大小写按固件报告）。首次先连主机默认不执行模式；见 host_agent/README.md。

- SW1 按 D-14 三路高有效：GP2 U、GP16 M、GP3 D（均板端下拉，NKK 公共端 3V3），全低或多高 INVALID；SW2–5 GP4/5 … GP10/11 接地 COM，两掷独立上拉。GP17 MIC_HEARTBEAT 固定低。GP12 PIO WS2812B-V5/W（16MHz、20周期/bit，T0H=312.5ns、T1H/T1L=625ns；[仿真](../hardware/simulation/README.md)），GP13 LED_EN（**非反相、默认关闭的负载开关使能**，绝不可接 5V PMOS 裸栅），GP14 MIC_OK，GP15 MIC_EN_SENSE。
- CDC DBX-JSONL-1：USB 枚举后 DTR 连通，发送 boot + snapshot，快照 1Hz 即心跳；不自动执行上电差异。用户拨动发送任务，接收与当前 boot/request/capability/revision 匹配的 result.deliver 后才发 result.applied；未知/部分/失败点亮错误，6s 未收到结果为未知。断连不重放。
- 安全版 RGB 物理电源不启用，麦克风物理使能永远关闭；M2 光效只验证开关/任务的目标语义，不代表实际断麦。只有在 PRE_PCB 电源构架审查、限流供电、到货验收通过后，才用 `-DDBX_BENCH_LED_ENABLE=ON` 编译台架 LED 版。USB 未配置或挂起时禁用 LED。
- 实机仍需验证：CDC 插拔/休眠、WS2812 波形与亮度/上电电流、两份 Windows 真机测量、麦克风 VDD/时钟/数据反灌和音频枚举。独立 UAC1 开发版只传输合成样本。
- USB VID/PID 借用 TinyUSB **开发示例**，不能用于对外发布或量产。USB 描述符申报 500mA，不证明实际端口供电能力或合规。

不允许为了让板子亮而取消上限、把裸 PMOS 接 GPIO 或直接将 470µF 接在 VBUS。真实电路只在独立评审及低压限流台架通过后接入。

## B6 先验证 USB 音频，麦克风不接线

安全版只有 CDC。第二次试验才用独立产物 `carefree-box-synthetic-uac1-uf2`，文件名 `carefree_box_synth_only.uf2`。它与 LED 开关版本互斥。GP13、GP14、GP17 固定低，GP18–20 不启用。请勿把音频接口或测试静音当成真实断麦证据。

```sh
sh scripts/test_usb.sh /path/to/pico-sdk/lib/tinyusb
cmake -S firmware -B firmware/build-synth -G Ninja -DPICO_SDK_PATH=/path/to/pico-sdk -DDBX_UAC_SYNTH=ON
cmake --build firmware/build-synth
```

本地 CMake 仍输出 build-synth/carefree_box.uf2，CI 单独改名。使用 SDK 2.1.1 锁定的 TinyUSB 子模块，原生测试仅替换 DCD 与 Pico 唯一 ID。默认版保持示例 PID 4001，合成版使用开发 PID 4041（十六进制）。接口 0/1 保持 CDC，2 为 AudioControl，3 为 AudioStreaming。alt 0 停流，alt 1 用 0x83 同步 IN，每 1ms 请求 48 个单声道 PCM16 样本，96 字节。开流失败和非法设置返回 STALL。设备控制器已接收的在途包不能撤回，停止时不重用该缓冲区。挂起、复位、撤销权限、切换 alt 会清空软件队列和相位。

### P1 到货后用跳线验证

1. 仅 Pico H、数据线、面包板、电阻和跳线。按 D-14 让 GP2/16/3 各经 10kΩ 下拉，GP4–11 保持上拉。断电布线，首次用安全版核实 COM。主机维持 dry-run，不接麦克风、LED 或外部电源。
2. 烧录合成版，检查 Windows 同时出现串口和录音设备 `Carefree Box SYNTH ONLY`（名称可能由驱动修饰）。SW1 全低时应输出零。关电后将 Pico 3V3 OUT（物理 36）经 1kΩ 接 GP16（物理 21），GP2/3 保持低，SW5 中位。重新上电后应输出 500Hz 三角波，样本峰值 ±960。不可用 VBUS、VSYS 或外部电源作跳线源。
3. 各保存一段稳定区间的 WAV，至少 100ms，建议 5s。仅选择合成设备，单声道、48kHz、16位 PCM，关闭自动增益、增强和重采样，避免监听回放。用 Python 3.12+ 运行下列离线检查。误选输入、音量缩放或系统处理也会导致失败，应先排查这些因素。
4. 重复启停、挂起/恢复、插拔与同时收发 CDC。结束恢复安全版。把设备 ID、固件提交、系统版本、格式、命令输出和异常记入台架记录。

```sh
python scripts/check_synth_wav.py blocked.wav --silence
python scripts/check_synth_wav.py enabled.wav
```

检查器允许起始相位任意，按样本比对，能检出单样本破坏和单个 1ms 测试包丢失。周期恰为 2ms，丢掉整数个周期可能无痕，不能靠此证明长时间零丢包。虚拟 USB 测试按类别拼接实际端点输出，检查信号、静音及损坏反例。拼接样本不代表连续实时传输。

### 进入真实音频前

- 合成源随 USB 请求生成，固定包长。独立 PCM 测试覆盖 24 位 I2S 左右槽、符号、队列清空、欠载和溢出，以及四种时钟偏差下的 47/48/49 样本调度。后者尚未接入 USB，不能直接给 96 字节端点发 98 字节。
- PIO 探针进入 pioasm 编译，按 125MHz、分频 20.34375、每帧 128 指令周期，理想无停顿时约 48003.07Hz。实际 FIFO、DMA、时钟漂移、SD 建立保持时间及端点调度未验证。真实捕获须选定时钟同步方案并处理在途包、断权后 DMA 清空与重新预热。
- [麦克风与结构评审](../hardware/PREBUY_REVIEW.md) 保留独立硬件许可链。GP15 反馈不能替代电压、电流和录音联合实测。
