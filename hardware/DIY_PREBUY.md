# 随盒｜个人 DIY 低返工路线（2026-12-31）

目标：尽量将问题留在电脑上解决，首次采购只买必要料；实际电气和隐私验收不降级。D-01～D-14（五个三位保持开关、8 颗 LED、60% 限幅、盒内麦克风及物理隔离、成品 USB-C、150×90×60 mm 包络）不变。**不要求现在购买任何东西。**

**当前先读 [采购前评审与三维预装配](PREBUY_REVIEW.md)**。合成音频已能独立构建，真实音频和结构仍未验收。

## 1. 已经可以零采购重复执行

| 验证 | 运行入口 | 证据边界 |
|---|---|---|
| GPIO→实际 C main.c→CDC 字节→实际 Python 宿主→C 回执 | `python scripts/virtual_bench.py` | 243 种冷启动组合、11 类命令五阶段闭环，抖动、异常/重复/分片结果、断开重连、过期请求、忙碌/超时、发送缓冲不足、LED GRB/挂起关断；能力由剧本返回，**不调用 Windows API** |
| Python 和便携 C 单元测试、真实 SDK ARM 编译 | 原 CI | 软件与构建证据，真实 GPIO 和 USB 枚举仍需实板 |
| LED 电源、瞬态、泄放、开关许可、watchdog 和 DIN | `python scripts/simulate_bench.py` | SPICE 行为模型；不是厂商器件最大值或实测 |
| 结构与音频容量筛查 | `python scripts/prebuy_models.py` | 早期算术模型与反例，保留用于对照 |
| 三维预装配 | `python scripts/assembly.py --out /tmp/box` | 几何包络碰撞、STEP 回读及替代件反例 |
| 麦轨泄放 | `python scripts/check_mic_path.py` | ngspice 放电与 SD 裕量，未验证真实器件 |
| CDC + UAC1 | `sh scripts/test_usb.sh /path/to/pico-sdk/lib/tinyusb` | 真实协议栈、模拟控制器、合成输入，未做 Windows 设备验收 |

虚拟台架直接编译 `firmware/pico/main.c` 与 core/wire，使用极小虚拟 SDK/TinyUSB HAL；time/GPIO/CDC/PIO FIFO 由脚本控制。没有模拟 RP2040 指令周期、USB PHY 或真实中断。报告见 `evidence/verification-virtual-bench.json` 和 `evidence/prebuy-models.json`；CI 每次生成可下载的新结果；[含机械模型的七项 CI](https://github.com/NopantsNobra/carefree-box/actions/runs/52890921645) 已通过。模型与真实台架均必须通过，不互相替代。

## 2. 买之前继续解决的三类重点

### A. 最省成本的电子架构

- 保持 Pico H 作为台架及可复用模块。优先评审 **模块式载板** 与裸 RP2040 两条路线：前者可复用已调通的 MCU，避免首次手焊 QFN、晶振/电源等新变量；不能因此将成品批准为 Micro-USB，也不能并接两套 USB D+/D-。先确定单一 USB-C 数据/供电路径和合法 USB ID，才能定最后板型。
- LED 先保证一颗能安全驱动，再验证八颗全部负载。比较现行 TPS22918 EVM、同精确料号的预焊适配板及可借评估板的总成本（含运费、转接、焊接）；**任何替代板先审原理图、CT、QOD、使能、电压域、保护与引脚**，不是为了省钱直接换成通用 MOSFET 或双向 I2C 电平板。仍须独立 5V 可限流电源，禁止电脑 USB 硬扛负载试错。
- 麦克风物理隔离必须保留。先完善具体门控原理、含芯片真实参数的失效模型、测量点和 I2S/UAC，再确定最少器件数。已比较单封装多通道与原分立方案，暂留 AXC 为待核候选，但不能把硬件许可/watchdog 替换为软件静音，现行 M4 样品 BOM 暂不下单。

### B. 结构与人机工程（先用尺寸，不用开模）

厂家资料核查：Raspberry Pi [Pico H](https://www.raspberrypi.com/products/raspberry-pi-pico/?variant=raspberry-pi-pico-h) 板面为 21×51 mm（不含插头和排针/插座堆叠）；NKK [MN24SS1G03](https://www.nkkswitches.com/products/toggle-switches/m/mn24ss1g03) 有 10.5 mm 拨杆、6.35 mm 直插端子、8.9 mm 螺纹衬套长度和 25° 拨动角；网页的 3D 预览标题实为 MN24SS1W01，不能当作 G03 精确 STEP。下单前依据 [MN 系列数据表](https://www.nkkswitches.com/getContentAsset/20719d51-5453-4658-a3ee-fb4e861f9578/103f40c3-37c3-4151-8dd5-292d281261fe/MN_ToggleSections_DP.pdf?language=en) 的对应后缀图及实际 MTS-103 批次图核对。SW1 10kΩ 下拉产生约 0.33mA，落在 NKK 金触点标注的 0.1mA～0.1A 范围；NKK 银触点建议最低 0.1A（额定大电流不代表小信号可用）。SW2–5 的 MTS-103 **只有确认低电平触点规格能覆盖实际电压和电流，方可采购**；若无法确认，比较相同保持式 ON-OFF-ON 的信号级金触点候选，不预先指定未确认料号、不改变外观/控制语义。

成品限制 150×90×60 mm。候选：沿前面板横排五只开关，顶部环形布置八颗 LED，背面单一 USB-C，内部预留麦克风声孔。不是外壳批准图。

**以下仅为初筛反例，新的三维预算采用 26mm 开关中心距、22mm 灯环半径及 60mm 导光区，以 [装配评审](PREBUY_REVIEW.md) 为准。**

`prebuy_models.py` 以 2 mm 壁厚、24 mm 开关中心距、20×22×32 mm 开关含装配工具包络、3 mm 间隙、24 mm 背面接口插头区、14 mm 载板堆叠及 12 mm 顶部光学堆叠筛查。**除外包络外均是候选预算而非料号尺寸**。结果：
- 开关相邻余量仅 1 mm；若实际工具包络宽度为 24 mm，间隙不足 3 mm。应在买前比较厂家完整外形图、拨杆全行程、螺母/扳手操作空间和焊接弯线。
- 假设 LED 小板（含焊点）外接圆直径 12 mm，环半径 20 mm，48 mm 导光区径向短 4 mm，56 mm 候选留下 4 mm；相邻圆包络（含 3 mm 间隙）只余约 0.31 mm。实际板形、扩散、灯管高度和均匀度仍需评审。
- 高度堆叠仅余 2 mm，不能先订外壳、开孔、导光件。对 Pico H 带针座、线材和开关的精确尺寸确认后再用 FreeCAD/KiCad STEP 做 3D 干涉检查；1:1 纸板打印面板检查手指拨动与标签位置，免费或极低成本。外壳先不定材质，PCB 连接器位置须保留配合公差。实际光学、手感、声学只能用样品验证。

### C. 音频及 USB（合成版已实现）

默认版只含 CDC，独立开发版支持 UAC1 合成音频。GP14/17 固定低，不采集环境声。候选音频为单声道 48 kHz/16-bit PCM，每 1 ms 96 字节（不含 USB 开销），I2S 两个 32-bit 槽时钟 3.072 MHz，10 ms 原始槽数据与 PCM 分别 3840、960 字节。不是已冻结格式，须按最终选定麦克风精确数据手册及 UAC1/Windows 兼容性评审。

**采购阻塞：原 INMP441 已停产。** 2026-12-31 核查 [TDK 官方 INMP441 产品状态](https://product.tdk.com/en/search/sw_piezo/mic/mems-mic/info?part_no=INMP441) 为 Obsolete，且 [ICS-43434](https://product.tdk.com/en/search/sw_piezo/mic/mems-mic/info?part_no=ICS-43434) / [ICS-43432](https://product.tdk.com/en/search/sw_piezo/mic/mems-mic/info?part_no=ICS-43432) 也停产；不能据旧电商模块名冻结生产物料。原 3.3V 门控只作为研究模型。候选：
- [MSM261S4030H0](https://dl.sipeed.com/MAIX/HDK/Chip_DS/%E9%BA%A6%E5%85%8B_MSM261S4030H0%28%E4%BD%BF%E7%94%A8%E7%9A%84%29.pdf)：旧版敏芯数据表 I2S、底部声孔、规格表工作电压 1.6–3.6V、正常时钟 1–4 MHz；1.8–3.3V 应用电路；[Sipeed 单麦模块资料](https://dl.sipeed.com/MAIX/HDK/Sipeed-I2S_MIC/Specifications/Sipeed%20I2S_Mic%20Datasheet%20V1.0.pdf) 有尺寸，优先询厂家当前生命周期、单片/预焊小板及实际供电工作范围。未确认在产，不能直接采购或替代。
- [TDK T5848](https://www.invensense.tdk.com/en-us/products/microphone/t5848)：厂商有新一代 I2S 方案，但 [DS-000479 表1/8](https://invensense.tdk.com/wp-content/uploads/2024/04/DS-000479-T5848-Datasheet-v1.0.pdf) 规定 1.62–1.98V 电源，**不可直接接既有 3.3V**，若采用须重做麦克风供电/隔离/电平、声孔和 footprint；不能因其它应用图出现 3.3V 就覆盖表中绝对最大额定值。
- 当前优先评审 **SEN0526 / MSM261S4030H0R**，与无 R 后缀方案分开。见 [SD 裕量反例、监督器和装配约束](PREBUY_REVIEW.md)。仍未确认供货、价格及适配性。

时钟偏差模型：假设捕获时钟 ±100 ppm、初始缓冲 240 样本、容量 480 样本，固定 48 samples/ms 在 120 s 内分别出现 336 个样本欠载（负偏差）和 384 样本溢出（正偏差）；允许 47～49 samples/ms 的理想自适应模型均无损失。**这揭示不能直接固定包长而忽略时钟漂移；并非证明 USB 端点或 Windows 支持此调度。** 后续：
1. 已完成 [CDC+UAC1 独立开发版](../firmware/README.md) 和虚拟 USB 测试，合成版由 USB 主机节拍驱动。后续仅用 Pico 做真实枚举、录音与串口并发实测。
2. 已覆盖虚拟样本、符号、声道、字节序、挂起、复位、缓冲及 PCM 可变包长算法。真实 I2S、DMA、USB 同步和实测时序仍未完成。
3. 隐私门撤销必清空未发 PCM、停止采样并输出静音；恢复后只可上传新样本。不得声称能撤回 Windows 已接收的数据，也不能把这一软件措施当成物理隔离。真实麦克风/门控完成实测后方可允许 MIC_OK。
4. Windows 音量、投影和重启预览可先在现有 Windows 机使用假设备/测试输入验证；真实重启默认禁用，需明确允许才做真实操作。不为这类软件测试购买五只开关。

## 3. 分阶段采购，非一次买全

| 批次 | 必需 | 可暂缓 / 复用 | 放行条件 |
|---|---|---|---|
| P0 虚拟 | 0 件 | 全部 | 完成 A/B/C 的采购相关设计输入及精确料号询价；优先软件、结构筛查 |
| P1 最小数字台架 | 1× Pico H、已有可复用的数据线、1 块面包板/跳线、10k 与 1k 电阻（按接线图） | 初始用跳线模拟三位置；开关可在确认规格后同单买 1× MN24、4× MTS-103。不必先买备用 Pico 或备用昂贵 SW1 | 确认型号、供货和裸板调试条件；装真实五开关才能关闭 G04 |
| P2 LED | 8 颗确认为同批 WS2812B-V5/W 的小板（可选低成本备件）、1× TPS22918 评审通过的电源开关台架、1× SN74LVC1T45 预焊适配、按接线图所需电阻电容/线材 | 尽量借 EVM、DMM、限流电源、示波器；已有工具不复购；买 8 颗可先测其中一颗再接全数 | 具体电路和供应商型号确认；能获得正确量测和独立限流供电才开始 LED 上电 |
| P3 麦克风 | 1 个生命周期/规格复核通过的 I2S 麦克风样品及最终评审的门控 BOM | 暂缓所有 B 组样品、第二 EVM 和大量转接板；前一批调试器材复用 | 麦克风重新选型完成、UAC/I2S 前置实现、实际门控设计审查、假负载测试顺序明确 |
| P4 结构/PCB | 首块载板/首件结构（后续） | 不买开模、量产件、裸芯片和定制 PCB | G01–G09 全部具备各自证据；原理图、封装、机械配合审查 |

P1/P2 可以在料号与量测资源确认后合并**一次经济采购**，但装配仍分阶段；不要为省一笔运费买未决器件。若无法借到示波器/限流台源，则先询当地创客空间、维修/电子实验工作台的单次使用成本，或暂缓这一步；不能用万用表读数冒充瞬态波形验收。仅已有普通 DMM 时，可以先完成开关通断和数字台架，不能完成 LED、隐私电路验收。不制造当前价格或库存；实际商家报价、商品规格、退换及预焊费用须核实后才能给订单。

## 4. 验收结论

软件/计算工作减少待实物验证的范围，不取消实际机械触点、USB 枚举、浪涌、反灌、电流、DIN 波形、Windows 目标动作、麦克风供电/时钟/数据隔离及结构装配验收。**本阶段无采购，也未授权 PCB 布线或微调 D-01～D-14。** 未决重点为真实 I2S/DMA 与 USB 同步、SD 电平和电源监督裕量、单一 USB-C 通路、器件封装和实际装配。
