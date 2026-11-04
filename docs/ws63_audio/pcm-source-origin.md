# PCM生成观察时间与预算输入

2026-11-04，前序6981064c6。当前goal继续ACTIVE；此为标准收集／交付与业务预算的前置修复，非时间执行或AUTO完成。

## 证据与改变

审计发现音源旧`audio_submit`参数是`origin + index × period`，即计划时刻，不是生成完成观测。
旧硬件证据和旧日志不改，不能事后将其generated字段重新解释为实测生成完成。
现用生成函数返回后立即读取的本板TCXO；可受抢占推迟，误差尚未独立定界，不是精确最后写样本时刻或纯CPU耗时。
绝对周期／跳帧规则不改，截止点保留**计划时刻+100000us**；私有`audio_submit_before`仅能收紧公开期限，不延长旧帧。

公开固定TX槽持有原生成时间，实际Host dispatch时按代次／ticket受锁查询；排队但尚未借出的、过期代次、停止请求、ISR和非dispatch查询明确拒绝。
平台→会话后端→服务→通道→原生TX完整传递，源流代次与原生父代次分开保存。原生结果保留原时间、期限及known标志。
旧诊断提交入口显式unknown，0是合法时间；不从submit或deadline倒推生成。应用／Controller结构和标准PCM内容没有新增私有头。
提交接受、资源退休、TX UNCONFIRMED和对端正式交付四类语义不变。

前4条有界任务记录`SOURCE_SAMPLE`／`SOURCE_SCHEDULE`／`TX_ORIGIN`／`TX_STARTUP`按代次与ticket相互核对。
`pcm_observation_evidence.native_tx_origin_observation`及`phy_evidence.py`只在新增成对manifest标志时要求此证据，保留旧报告行为。
提交返回可被Host任务抢占，不要求accepted_us早于native submitted_us；两条本地时间路径分别核对。
这些记录不证明跨端校准、标准r1定时交付、30ms端到端或所有帧均完整捕获。

## 验证与重现

- `host-pcm-origin-20261104-r5`默认178/178、`host-pcm-origin-pool-20261104-r3`大池179/179 ASan+UBSan通过。
- 新测试覆盖真实dispatch、0时间、错误ticket/代次、ISR、取消、期限溢出／收紧，和生成延迟1250us仍保留计划期限。
- 工具121项通过：41观测、12PHY、34配置、8campaign、17安全、9参考复现。
- 初期r1/r2主机测试的虚构ticket安全桩失败保留；已改为真实提交再由安全门拒绝，不修改安全要求。
- SDK node1 r1/r2因调用链审计仍引用旧wrapper失败，原记录保留。更新为新路径且检查安全门、源查询、服务和原生提交的实际边后通过。
- `build-pcm-origin-node1-20261104-r3` signed SHA256 `ad760c7b86783bad2ffbbb553cc5a933867644e349408271e35069d6355863e2`，清单387/387。
- `build-pcm-origin-node2-20261104-r1` signed SHA256 `0706740361c0c3f0d01ba40802c3a43e38302f928a269343e13c5904cbc93809`，清单389/389。
- `stack-pcm-origin-node1-20261104-r1`所选OPEN2720B／构造2880B保持；不是ROM／异常／间接路径的完整栈上界。组件SRAM输入123788B（较前序+520B）、RW123774B、非SRAM代码/RO145042B；不含整套厂商栈、对齐、堆／栈及Controller EM。

原始目录统一位于`artifacts/ws63-audio/`。软件证据索引`pcm-origin-evidence-20261104-r1/index.json`保留源码快照、命令、原失败、host、两SDK与审计。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/pcm-origin-evidence-20261104-r1/index.json
```

此阶段未烧录／复位板。非零A/R仍UNSUPPORTED；标准收集／交付执行、业务预算planner、真实AUTO切换及全部未通过M0～M5保持未完成。
