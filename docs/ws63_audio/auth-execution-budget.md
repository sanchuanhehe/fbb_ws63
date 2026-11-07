# AUTH执行预算与发布参考复核

接续8c61a517，完整goal ACTIVE。先复用已有失败证据，再增加隔离的有界观测；不改
正常安全检查、协议r1、2ms本地门槛、B60ms、无线参数、队列/credit或验收条件。

## 已有ENABLE STALE的准确返回边界

422cf60f，control-pending-tail-g305-20261107-r1，T301在ENABLE/op2失败，尚未START。
原日志已有足够元数据，不必另加重复快照：

- PRECONSTRUCT_REFERENCE：ref123→123、anchor coarse53112/fine120，result0。
- PUBLICATION_GUARD：checks1、stage2/REFERENCE、published0、result-7；ref123→124，
  同一已协商instant的anchor coarse仍53112，fine从120变121。
- final_reason4/MAPPING，CHANNEL_BUILD_RETIRED：installed1、scheduled0、
  retained_at_return0、crypto_consumed1。这里installed不是完整native LINK_READY。

`native_start_admit()`调用`reference_check()`，后者在新父参考上重投影原instant，
精确比较coarse/fine；差1us即返回STALE。失败发生在clock-latch/lead检查前，因此
clock/lead为0不是测得无线时钟0，也不能归因为发送提前量不足或scheduler已失败。
`ws63_native_iob_start_configured()`保存已消费身份，再安全回收未发布资源；channel
禁止以同crypto epoch重试并关闭父连接。资源退休没有撤销子key/IV命名空间的消费。

**已定位的是返回条件，1us变化的机制仍未知。**原生采样/量化、参考更新、漂移及其他
关联误差尚未区分；这不是已经建立的物理误差界，也不是±1us通用许可。不能直接
放宽比较、移动本地anchor/r1、复用已消费身份，或把正常复位重试成功当可靠建立通过。
后续需要把实际参考采样区间、安装几何和误差预算一起论证，再决定正常协议恢复方案。

证据`artifacts/ws63-audio/auth-guard-review-20261107-r1/`包含review/index/verification、
冻结源码和精确源ELF/manifest/raw UART引用，14/14哈希匹配。临时复核脚本driver.py
只读解析原记录，不操作设备；原构建、原FAIL与reset-only重试均不改写。

## 当前AUTH观测缺口和接续顺序

71bd正常基线的同SDU seq52已有Host入口、AUTH/CONTROL_AUTH marker、timer及正式RX
关系：AUTH点间1838us是墙钟跨度，包含IRQ、抢占、调用者收尾及观察开销，不能直接
称为鉴权纯CPU时间。当前`ws63_parent_auth_poll()`从原osal_irq_lock至restore包围
parent/安全队列、父关联观察/原生鉴权谓词及seal。这支持优先核查IRQ排除区间，尚不
证明1838us全程关中断，更不是WCET或Host响应保证。

下一隔离观测将保留原执行顺序和返回值，按父代次、调用序号、AUTH状态及控制phase
记录：进入前、lock后、原guard结束、queues后、observe后、seal后、restore前与返回后。
分别报告lock内的观测区间和包围lock/restore的外侧墙钟区间；不把二者或子调用差值
称为纯CPU成本。固定所有者保存最后一次及媒体phase最大区间，不分配逐帧堆/队列。
坏观测时钟、饱和和重入只使观测不可用，不能改变安全/媒体结果。冷输出在真实安全
退休后完成，正式应用回调仍在任务上下文。

先用模型验证这些边界、异常/取消/退休及observer-off，再用双板正常PCM候选测量。
新增clock reads本身会扰动时间；必须标出观察开销和未做同源码off/on对照的边界。
保留422cf镜像及压力/正常对照，实测最大值不升级为最坏上界。依据阶段证据才优化
不可抢占工作，再接正常0x25/26更新、在途代次与现有业务planner的共同预算。
安全负面/普通SLE/故障恢复/1000启停/角色长测与物理E2E均继续未完成。
