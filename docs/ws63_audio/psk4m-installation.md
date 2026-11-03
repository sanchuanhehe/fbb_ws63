# P1 隔离候选：4MHz / 帧类型2 / MCS10

2026-11-04，前序d37869290。当前goal ACTIVE；本候选为高速通路接入，仍用320B/10ms/60ms
以隔离PHY变化，不代表48k24双声道/30ms或AUTO完成。旧固件、失败记录与ROM/Flash备份保留。

## 原生依据与有限交集

复用原有ABI对象，新增 `abi-psk4m-install-20261104-r1` 固定原库审计及头文件快照。
Controller SHA `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
`evt_task_gle_comm.c.obj` 的MCS索引10→0x0b→rate=3/polar=2；本机
`sle_factory_manager.h` 对应8PSK/3:4、PHY4M=4、pilot16:1=3。
结合IMB init_phy_sed/config_mcs写入位置，标准MCS10与原生3/4具备可测试交集。
不把其他索引及不同码率的名称直接当作已验证映射，也不接受8:1的静默降级。

原生frame字段使用0/2，对应标准frame0/1；该映射及PSK BCH输出复用
`syncword-milestone.txt` 的本机512向量、两角色硬件ABI核对，未重复运行该实验。
PSK同步字位于SED182/184和178/180，不能只改原GFSK的SED6/8。

## 单一配置与安装顺序

`audio_ws63_profile` 中显式候选：frame1、bandwidth2、pilot2、MCS10、CRC24、MIC4、
双向单新包/flush1；每方向完整331B PHY存储时长349.25us，取整350us，
加125us间隔并按125us槽取整=4槽，事件共8槽。原生容量/父时间轴仍重新检查。
固定候选是P1入口，最终业务驱动AUTO仍由独立选择/事务链路完成。

`--pcm-psk4m` 仅允许与secure/aligned PCM显式入口一起使用，默认0；CMake二次校验。
不允许与20ms/周期切换混用。普通profile保留旧值及旧入口。
配置增加私有phy_profile，默认0。默认构建明确拒绝非零，避免绕过显式实验选项。

owned init边界在原厂初始化之前设置env60/61=2、62/63=4；原厂update返回后安装：

| 字段 | mask / value |
|---|---|
| SED92：双向4MHz及TX8PSK | 0x6707 / 0x6404 |
| SED168：TX frame2 | 0x0c00 / 0x0800 |
| SED154：RX frame2、CRC24 | 0xe000 / 0x4000 |
| SED126：TX/RX16:1及TX3/4 | 0x003f / 0x003b |
| SED182/184、178/180 | 同一已协商PID的标准PSK同步字两32位输出 |

所有写入读改写，只处理 owned/generation 受控实例。原厂完整init后再次安装，私有加密安装后
回读一次，首次create_es_task检查全部字段。原厂update后持续恢复候选配置，防止其清零速率位。
不触碰密钥/IV/计数器，不改变TX/RX所有权或credit含义。原生set_param空成功未用作更新接口。

pre/post START进行有界寄存器检查；异常锁定故障，后续恢复字段也不重新允许该会话发送。
post检查只能证明回调返回时的值，不代表射频分析仪确认，也不能倒推每一个内部指令时刻。
`PHY_OBSERVE` 只在任务报告阶段输出固定小快照及计数；没有ISR打印/应用回调。
观测保留到slot复用并核对generation，不把已退休env继续解引用。

## 主机、构建与栈

`host-psk4m-install-20261104-r2`：139/139 ASan+UBSan通过，包括默认/20ms/切换回归，
新增PSK提案、真实wire→plan→installer链路、两个角色、字段损坏拒绝、运行期故障保持，
以及实际私有加密所有者与安装器的成功/失败/退休模型。它们不是硬件验收。
25个PCM profile工具测试及8个campaign工具测试通过；混合PHY候选、缺安全/对齐的组合被拒绝。

SDK两端成功：

- `build-psk4m-node1-20261104-r1`，signed SHA256
  `40b1207106ff018b8523f7317b854a22b62b60b64bba05778b4c03a668778df9`。
- `build-psk4m-node2-20261104-r1`，signed SHA256
  `18e075721b69017760576344733970c177126e1810445be63eb748003e23a810`。

完整构建命令、源快照、库/固件/工具哈希见各manifest。以本文件所在提交定位实现；
构建时base为d37869290加保留增量，不能仅用旧base重现候选。
`stack-psk4m-node1-20261104-r1`：选定OPEN入口相加2528B、尾调用驻留2496B，
音频输入SRAM段83268B（比前候选+104B），均非整机或完整调用峰值；待硬件记录实际水位。

## 实验和验收边界

硬件前先本地提交；随后授权J-Link23121301/23121305正常应用分区烧录、nRESET及完整采集。
既有capture加入明确psk4m manifest标记并要求两端一致。原控制验收器与历史失败不改写。
若其固定GFSk预期不识别本候选，仍保留原总FAIL，另核对协商wire、实际PHY字段、正式PCM回调、
内容、消费、资源及安全观测，不能仅以字段回读宣称空口或业务通过。

重现：沿用README已有secure aligned3s build/flash/control命令，build加 `--pcm-psk4m`。
build/audit/test不访问设备；serial_flash修改授权app分区并复位，control_campaign复位并采集。
实际烧录、运行、角色交换、故障和时延结果在后续增量填写，不预先记通过。

默认secure GFSK构建 `build-psk4m-default-node1-20261104-r1` 也成功，构建器验证仍为v4 profile；
未因先构建PSK而沿用宏。三次构建清单分别通过完整哈希校验。
本里程碑证据索引及提交回执：`psk4m-install-evidence-20261104-r1/`。
