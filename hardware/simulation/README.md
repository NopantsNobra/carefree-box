# 随盒 D-14：采购前电路仿真

> 这里保留第一轮 1kΩ 麦轨与 0.3V 门限的历史对照。SEN0526 + AXC 候选另按低于 100mV 筛查，采用 560Ω 研究值，仍暂停采购。见 [后续评审](../PREBUY_REVIEW.md) 与 `python scripts/check_mic_path.py`。LED 支路不变。

日期 2026-12-30。**实际执行 ngspice DC/瞬态等效电路仿真 + 离散心跳时序 + 从真实 PIO 程序提取的灯珠数据时序。** 先仿真再采购。证据类别 `circuit_behavioral_simulation`，不是物理验证，不能用本报告替代原理图或台架测量。模型参数与范围见下，所有超出范围的故障仍待验证。

## 复现

Linux 环境安装 `libngspice0`（本地实际 ngspice 44.2 共享库，无需 PySpice）。亦可用 KiCad 关联 SPICE 查看等效网表；这些 `.cir` 不是生产原理图。

```bash
python scripts/simulate_bench.py --emit-netlists hardware/simulation --waveforms evidence/bench-simulation-waveforms.csv
python -m unittest discover -s . -t . -p 'test_*.py' -q
sh scripts/test_firmware.sh
python scripts/check_pcb_gate.py  # 物理门禁仍未达成，预期非零
```

- [原始判定 JSON](../../evidence/verification-bench-simulation.json)，[采样波形 CSV](../../evidence/bench-simulation-waveforms.csv)。JSON 每项同时标记是否为**预期反例**，不能把复现缺陷的 PASS 理解为所对应旧电路安全。全部场景的参数及网表由脚本生成；本目录保留代表性网表。
- CI 新增 circuit-simulation 独立任务，重跑失败则 CI 失败。软件测试、目标构建与此仿真分别保存证据。
- 采用基于数据手册的自建等效电路。TI 提供 TPS22918 的未加密 PSpice 包 SLVMBI6，但此次无法取得 ZIP，因此**未使用厂家宏模型**，不冒充晶体管级预测；模型也没有模拟 RP2040 USB PHY、厂商内部 PWM、动态保护环路、板寄生、EMI、晶体管温升。

## 结果：先找到问题，再修正

| 场景（均为仿真） | 旧方案的结果 | 修订方案 |
|---|---|---|
| 8×60mA 同相 PWM、400Hz、60% 占空、47µF、0.4A 限流 | 最低 2.917V，低于 4.5V 设计筛查线 | 独立 0.65A/47µF，正常模型 4.926V；0.60A 脉冲、4.85V 源、0.25Ω、58µF 容差角 4.697V |
| QOD 直连、470µF | 数据手册限制总 C≤200µF；模型关断 20ms 后 1.056V | 删除 470µF；47µF 名义值、总 C 58µF 角、1kΩ 泄放；正常关断 20ms 小于 0.3V |
| 外部 5V 突然断开、Pico 仍在发 EN | 不应依赖失去 VIN 的 QOD | 58µF + 1kΩ、最坏注入 10µA、无 LED 负载的模型，200ms 后 0.164V |
| V5/W 5V 数据时序 | 原 8MHz PIO 的 T1L 约 375ns，低于 V5/W 数据手册 580ns 最小值 | PIO 改 16MHz、20周期/bit，T0H/T0L 312.5/937.5ns，T1H/T1L 625/625ns；阻容与时钟角点通过 |
| 1G123 CLR 释放时 HB 恒高、MCU_OK 高、SW1 中位 | 单一看门狗 Q 初始误脉冲（模型 20ms 起许可） | 双边沿、短/长独立电源监督、RC 施密特滤短毛刺；恒高低/看门狗冻结/掉电/启动均通过模型 |
| 麦轨 QOD 不可用、回灌应力 | 需另行验证 | 3.3V 负载开关 + 永久 1kΩ 泄放、总 C 名义≤10µF（模拟 12µF 高角）、100µA 注入：持续 VIN 正常关断后 5ms 约 0.0034V；失 VIN 后 40ms 约 0.214V |

### 电源支路模型

TPS22918 使用受限的电压跟踪电流源、典型 1nF CT 的 10–90% 上升 2.54ms@5V，仿真 ±20%（不是数据手册保证的全温限值），源/开关/引线合并 R=0.15–0.25Ω 假设。独立电源限流理想化，输出 QOD 使用保守数据手册 30Ω@5V 和 35Ω@3.3V，VIN 掉电不给 QOD 放电信用。电容 38/47/58µF（47µF ±20% 与小板去耦取整）；最初单颗测试 11µF。额外 1kΩ 常驻泄放模拟 10µA LED 注入、0/30/100µA 麦轨回灌应力。PWM 电流负载为 400Hz 和 2kHz、同相 60% duty、0.48/0.60A 应力；电压低于 3.5V 时等效负载折返，不是 LED 芯片实际 I–V。先等待 20ms 发送数据，避免满亮负载与电容启动叠加。

通过条件预设：点亮期间 VOUT≥4.5V（工程筛查线），电源抽取≤设定限流，QOD 直连 C≤200µF，正常 EN 关断 20ms 后或外电失去 200ms 后 VOUT≤0.3V。麦轨 3.0V 在线筛查，正常关断 5ms、掉电 40ms ≤0.3V（**只是电压指标，不等于断麦/无声**）。麦轨模型空载加泄放是放电保守情况；真实假负载、模块电流和音频还需测量。

### 生产 USB 预算可行性（不冻结）

明确选购 Worldsemi WS2812B-V5/W（V6.1 数据手册，亮度测试工作电流 12mA/色、静态中心值 0.6mA、2kHz PWM），不是用历史 60mA/颗直接证明生产预算。为候选方案设 0.36A 同相脉冲压力（8×3×12mA×1.25），另加 8mA 静态与 1kΩ 泄放，主控及其余支路沿原提案预留 92mA；从 500mA 总额度中分配 408mA 给 LED。该模型得到 VOUT 最低 4.757V，LED 分支峰值约 373mA，叠加 92mA 约 465mA。**这是有条件的设计估算**：未证明实际 V5/W 最大电流、电脑端 USB 电流承诺、输入电容合规、保护器件及量产电源，也未决定正式 USB-C 架构。台架始终使用独立供电。

### 开关与看门狗

SW1 MN24 的实际六端子连接，2 为供电，3–5 为桥接；导通触点使用 100Ω（远大于金触点正常值）、断开 1TΩ，输入 1kΩ 串联、10kΩ ±1% 下拉、注入 1µA，3.0/3.6V 两角。中心许可阈值按 2V/0.8V 做模型筛查。遍历三位置、断公共端/桥线/各路、对电源短路和触点卡死。**卡在中位的机械故障仍不可判定**（当拨杆位置与内部触点失配，电气中位授权依然存在），不得称为覆盖任意单点故障。

独立许可链等效时序：TPS3808G33 两路 RESET 分别 20ms/300ms 典型（数据手册 min/typ/max 12/20/28ms、180/300/420ms）；短延时解除两颗 SN74LVC1G123 的 CLR，长延时加入总 AND。心跳分别监测正、负边沿，20ms 周期；每个单稳态 R100k/C470nF 的实际时长待实测，模型扫 30/47/70ms。33k/100nF RC（2.6–4.4ms 角点）、SN74LVC1G17 施密特门阈值保守扫 1.48–2.4V/0.89–1.2V、±5µA 注入；将 ngspice RC 波形输入离散模型。1ms 毛刺未触发，正常重复边沿能授权；软件锁死恒高或恒低在超时后关闭，SW1 离开中位、MCU_OK 撤销、电源失效立即撤销逻辑许可。**脉宽足够的孤立干扰可产生有限时长授权**，这不是完整窗口 watchdog。所有实际 MIC_OK/HEARTBEAT 固件仍固定低；未完成 G07 之前不接真实 MIC，不声称隐私安全。

### 数据路径

从实际 PIO 四条指令读取延时和 `main.c` 配置时钟，校验 8×24 bit 传输/20ms 帧间隔。RC 等效：68Ω 串阻 + 假设输出 10–30Ω；输入/线 C=15–100pF，模拟 4.7V，时钟 ±1%；用 V5/W VIH≥0.63VDD、VIL≤0.7V 计算保守高/低宽度，对照 V6.1 表中的 T0H 220–380ns、T0L 580–1000ns、T1H/T1L 580–1000ns、RESET>280µs。此模型不含传输线反射、器件内部整形、实际 VCC 斜坡或整链电气误码。

## 剩余阻塞
- G03–G07 未实测；实物批次、开关安装方向、LED 总电流/纹波、上/掉电、瞬态反灌、实际 UAC 和 Windows 仍需测。
- 采购后冻结真实电源/输入条件和电流峰值；正式原理图 G08/G09 不能因软件仿真 PASS 自动通过。
- 下一步先按 [修订台架 BOM](../BENCH_BOM_WIRING.md) 采购，接线/复测；需要更多器件级模型时先取得厂商原生宏模型，复核与比较等效模型。

## 参数来源
- TI [TPS22918 SLVSD76C](https://www.ti.com/lit/ds/symlink/tps22918.pdf)，§6.5/6.6、8.3.2.2、8.3.3。[产品页 PSpice 包](https://www.ti.com/product/TPS22918)。
- TI [SN74LVC1G123](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)，§4/5/8；[TPS3808](https://www.ti.com/lit/ds/symlink/tps3808.pdf)，§6.6/7.3；[SN74LVC1G17](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)，§5.5；[SN74LVC1T45](https://www.ti.com/lit/ds/symlink/sn74lvc1t45.pdf)，断电 Ioff/VCC isolation。
- Worldsemi [WS2812B-V5/W V6.1](https://www.world-semi.com/web/userfiles/productfile/WS2812B_V5WDatasheet_V6.1_EN.pdf)，p1–3。
- NKK [Series M toggles / MN24](https://www.nkk.com/pdf/toggle_M.pdf)。
