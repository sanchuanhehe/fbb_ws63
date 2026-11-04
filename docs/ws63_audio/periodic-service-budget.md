# 周期SDU服务时间轴与无线组起点

2026-11-04，前序 `151492f99`，当前4MHz业务自适应PCM goal继续ACTIVE。
这是时隙几何之后的逐SDU服务工作包，不将模型、原始参数或控制器退休当作应用验收。

## 先纠正组起点与同步锚点的混用

本机T/XS10002-2025 V2.2.0：§3.35、§6.5.2.1、§6.5.3.2.2和§7.3.2.37，
PDF SHA256 `2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`。
复用已提取全文 `artifacts/ws63-audio/radio-reference-20261102-r2/T-XS-10002-2025_V2.2.0_.txt`，
重新核验SHA256 `19c117b710a66ca24a17defb6f90e77a62481675eba7cdbc6a3665fdc7a07ad5`，
与原result.outputs一致。未换版本，也未重新拆参考全库。

明确分开：

- ESTABLISH生效时隙及无线事件组起点；
- 事件组内部的时间同步锚点时延A；
- 时间同步参考点时延R；
- 服务周期P、组周期G、FT组数，以及实际消费时刻。

按§6.5.3.2.2的时间同步式，n=G/P：发送侧收集阈值为
`组起点 - (n-1)×P - R`，接收首SDU交付目标相对组起点为
`A+(FT-1)×G`，后续SDU按P间隔交付。它们不应反过来平移无线组起点。
标准部分描述对R有不一致措辞，本实现依据该节明确的时间公式保存其输入意义，
不据旧Host或某参考芯片偏移自行改变公式。

审计发现：旧`audio_iob_plan_build`把A传入`audio_radio_project`，原生适配又在父相位、
legacy起点和发布复核中使用同一A。这把服务交付偏移混成了RF起点的细时间。
该非零行为只覆盖过主机私有模型；已验证正式服务profile一直要求A=R=0，
所以不撤销已有硬件内容/回收证据，也不宣称旧非零模型证明过协议符合性。

修正后的通用plan只投影无线生效instant，保留A在`periodic.delivery_offset_us`中。
原生尚无按非零A/R执行SDU交付的机制，因此先检查字段宽度并明确UNSUPPORTED，
不继续用平移RF伪装支持。将来接入真正收集/交付时钟后解除此临时入口限制；
它不是标准或芯片禁止非零A/R。T的本地fine关联、30bit回绕、提前500us、父guard均保留。
`audio_radio_project`仍可投影显式物理偏移，命名/注释不再冒用标准SDU锚点时延。

旧private translate模型用A=1/124/37us制造物理fine的例子现改为非零拒绝；
T参考自带fine=0..124及30bit回绕继续正测，任意fine父窗口仍由独立预算模型覆盖。
新增反例要求：只改A=37→20000us时，RF组起点不动，而各向交付目标正确移动。
所有失败输出保持不变，静态不支持与当前父资源不足分别报告。

## 服务预算的真实缺口

统一slots预算只给几何、事件机会和新PDU计数；还需逐SDU核查：

1. 收集窗口及源产生相位/抖动，批次装载前是否已完成复制/准备。
2. 每个分片分配到哪个明确的新传机会，不能把所有NSE当保证新业务服务。
3. 最后一片到达加Host处理上界，是否早于该SDU的交付目标。
4. 交付、额外数字sink等待和时钟映射误差之后，是否满足准备完成→消费期限。
5. 新包计数/39bit nonce、credit、固定池和当前真实父窗口是否支持同一方案。

现有A=0、FT1诊断不能证明第3项：非零PHY传输结束在组起点之后，
而该公式的交付目标在组起点。实际任务回调和60ms sink确实收到内容，
但尚未按上述r1执行标准周期交付；不能因此宣布完整同步协议或30ms目标已通过。
既有正式回调内容统计继续保留，不能用改验收器覆盖这个时间契约缺口。

多SDU也不能直接循环旧owned装载：本机原厂`prog_hci_data+0x98..0xbe`将
env224/228连续计数给aux16/20并逐新输入递增；目前owned每次直接cal_basecnt。
本机cal_basecnt/set_basecnt/update_dataid和原始HCI循环已在radio-opportunities.md审计，
本轮不重复提取、不声称新发现。需要下一步实际实现安全的逐载荷映射及空批次/取消规则。
flush第三参原厂仍逐输入传0；不可擅自称作组内SDU ordinal。

下一步将以上约束实现成C端有界服务预算，明确每SDU准备、机会、交付、消费及误差，
用于业务planner；它不替代本机能力、对端接受、资源快照、加密和真实原生执行证明。
当前单SDU/组、新包1/flush1限制保留；不直接放开5ms或将旧mono10ms称成stereo5ms。

## 组起点修正验证

默认host-group-start-semantics-20261104-r3：148/148 ASan+UBSan通过；
大池host-group-start-semantics-pool-20261104-r1：149/149通过。
r1初版新增反例在检查原oracle seen之前清零fixture，导致测试自身失败；另有非零delay
遇到大父占用时先报RESOURCE的次序问题。r2修正fixture后仍保留后一失败；r3将明确
不支持的delay宽度/能力检查提前，未放宽parent/airtime或改成功门槛，全部失败日志保留。

SDK build-group-start-node1-20261104-r1构建/链接检查通过，404/404清单哈希一致；
signed SHA256 f9907fb6e9ff6e87d25358ee0a92783631424fa7794b2ccce694542f67ed3135。
stack-group-start-node1-20261104-r1：所选OPEN2720B、构造2880B不变；
组件SRAM输入122988B、RW122974B不变，非SRAM代码/RO142992B；ROM/间接/context未知边界不变。
仅构建node1，未烧录；硬件仍为151492f99记录的8066c924两镜像，不移用其硬件验收。

复现命令：
```
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
TMPDIR=$PWD/artifacts/ws63-audio/native-start-milestone/tmp python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --pcm-secure --pcm-layout-capture --pcm-tx-align4 --parent-fresh-pair --pcm-playout-tracking --pcm-duration-ms 3000 --parent-timeout-ms 2000 --iob-open-lead-events 20 --startup-policy ready-gate --pcm-psk4m --pcm-1440-pool --pcm-1440-session --pcm-1440-event-margin first
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/NEW_BUILD artifacts/ws63-audio/NEW_STACK
```

完整源快照、失败/通过日志、标准摘录定位、固件及提交回执索引：
artifacts/ws63-audio/group-start-semantics-evidence-20261104-r1/。
未新增执行支持，不计完整标准服务、实际AUTO、5ms/30ms或M0～M5通过。
