# Map修复后的SLE与320B构建准备

2026-11-13，组件源码ba794e00，接续49be82bc。空ISO交替矩阵仍在运行，本次只
构建，不复位/烧录或改变该矩阵。无C/H/component改动，既有无关文件继续不触碰。

新增正式配置tools/ws63_audio/configs/pcm320-baseline.json，完整复用此前
build-llcp-token-pcm320-node1-20261108-r1/driver-command.json的业务参数，记录该
driver SHA及原manifest base2e82f64a。保留16kHz/LE16单声道320B/10ms、60ms缓存、
名义3000ms源、ready-gate、lead20及父超时5000ms。原构建的base并不代表其全部
dirty源码，本次实际使用315项当前组件输入，不以旧commit代替源快照。

60ms是原320B控制档，不替代已批准的低缓存/低时延目标；有限3s源也不替代持续
运行或M5长测。本阶段不同时改无线、缓存、r1/2ms或credit；不采用48k/1440B压力
配置。配置本身只有参数，不授予20ms/5ms、AUTO、安全或真实音频能力。

四份SDK均exit0，构建清单逐文件SHA核验通过，315项C/H/CMake/component与当前
源码、此前410/411模型输入一致。两PCM argv逐项匹配新配置；manifest核对实际
采样格式、320B/10000us、cache60、duration3000和clock-retry版本1。两普通SLE
构建没有PCM/service-channel启用，不将编译成功写成硬件SLE回归通过。

| 构建 | 签名镜像SHA256 |
|---|---|
| build-open-clock-retry-ssap-node1-20261113-r1 | bb0c9e4d5d28b176a25fe20abd223280d86bf85bf5723570d5d6e42f42861102 |
| build-open-clock-retry-ssap-node2-20261113-r1 | 77e1379c47c7e276f75c7d7ce23e3c3cf4cc4df674c3ba79664c0cfbfd9487cf |
| build-map-pcm320-node1-20261113-r1 | e80f2ca17baa0902f7a442eec2eb93f59fc756385c236c7d6ebbf6d631830f1c |
| build-map-pcm320-node2-20261113-r1 | 5febaf978f74659cc11a45d3ab04b0d02bcf38be506ca2439267fcc9a8e7cf5c |

复用configs/README.md的JSON命令，PCM使用pcm320-baseline.json的arguments；普通
SLE使用sle-control.json的arguments与ssap variant。build_audio仅构建/保存artifact，
serial_flash会写应用并复位，control_campaign会复位/采集。精确argv/cwd、固件、
ELF/map/哈希、source/tools快照和结果在各构建目录及
artifacts/ws63-audio/map-regression-build-preparation-20261113-r1.json；汇总完整性
索引为map-regression-build-evidence-20261113-r1。临时编排在/tmp并归档，正式工具
与配置/说明入Git。

此里程碑无上述四固件的硬件结果。先完成当前map空ISO门槛，再运行原320B正式
应用回调和序号/内容校验，分别报告交付、消费、资源及UNKNOWN；随后普通SLE
回归。未执行的安全/恢复/长测和全部M0～M5项目继续开放。
