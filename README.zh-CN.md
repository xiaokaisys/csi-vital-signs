# 一张网卡做 CSI 生命体征

AX211 直通给 KVM 虚拟机，手机当 AP。从信道状态信息里把呼吸和心率读出来。没有 SDR，没有第二块射频。

[English](README.md)

## 先说结论

网卡在 `0000:00:14.3`，用 vfio 直通进 Ubuntu 22.04。guest 内核必须是 6.5.0-15-generic，因为 PicoScenes 的驱动包只编了这一个版本，而且驱动闭源。固件必须是 API 83 加上配套的 PNVM，Ubuntu 两个都没有。完整流程和那些不吭声就失败的地方在 [docs/setup-zh.md](docs/setup-zh.md)。

流量靠 100 包/秒的 ping 打到 5745 MHz 的 iPhone 热点上。这样大概能拿到 90 帧/秒 CSI，1001 个子载波，4 路流。

## 呼吸

同一个链路，同一个人，两种呼吸节奏。

| | 峰值 | 换算 | 峰/中位 |
|---|---|---|---|
| 自然呼吸 | 0.1502 Hz | 9.0 次/分 | 415 |
| 按 4 秒周期 | 0.2503 Hz | 15.0 次/分 | 233 |

让人改节奏，峰就跟着走，在另一个频点上的泄漏低 23 到 59 倍。后面所有结论都建立在这条对照成立的前提上。

![呼吸](figures/breath_compare.png)

## 心率

160 秒。先静坐 60 秒，做 25 个深蹲，然后坐回去。

83.8 bpm，峰/中位 31.2。置换检验 p = 0.001，六项 Holm 校正后 p = 0.006。

真正有说服力的是对照：

| 对照 | SNR | p |
|---|---|---|
| 呼吸带，已知 9 次/分的采集 | 77.3 | 0.001 |
| 呼吸带，屏气采集 | 2.8 | 0.93 |
| 心跳带，屏气采集 | 7.3 | 0.35 |

第一行不通，后面全都没意义。第二行是一段本来就没有呼吸的数据，检验什么都没找到。第三行是同一条带上周期性更弱的一段，同样没过，前后一致。

前 80 秒单独拿出来是 84.0 bpm。十个互不相交的子载波组里有三组能独立通过，三组都落在 83.5–86.4。

![心率](figures/hr_final.png)

## 哪儿不行

**屏气。** p = 0.35。人体挡在收发之间在这个链路上要吃掉 7 dB 左右，静息心率又比运动后低，这就丢了。

**6 GHz。** 切到 5955 MHz 是成功的，`array_prepare_for_picoscenes` 不报错。但这里没有 6E 的 AP，一帧都没采到。只能确认射频能调过去，别的一概不知道。

**子载波一致性。** 一个共模干扰在十个子载波组里表现出的“一致”，和真信号完全一样。我拿一个 62.7 bpm 的结果高兴了大半天，就是这个东西。写在了 [docs/results-zh.md](docs/results-zh.md) 中间那节，估计是这个仓库里最有用的一段。

## 目录

```
code/       采集辅助和分析脚本
figures/    结果图
data/       两段小的环境采集，用来跑通解析
docs/       环境搭建记录、验证报告
```

`code/gexec.py` 和 `code/guest_pull.py` 走 QEMU guest agent，guest 里除了 qemu-guest-agent 不用装别的。`code/hr_paper.py` 是 Sensors 2024 那篇的流程：CSI ratio、Savitzky-Golay、旋转投影、HSR/CME 选子载波。`code/paper_validation.py` 是预注册的那套方案，跑完直接打出上面那张表。

## 怎么跑

先把直通弄通，见 docs/setup-zh.md，包括那些静默失败的步骤。

然后在 guest 里，手机连上，ping 打着：

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

用 `guest_pull.py` 把文件拉出来，再

```
python code/paper_validation.py
```

解析结果第一次运行时会缓存在 `/mnt/vault/csi_cache`。

## 已知缺陷

没有心率真值。83.8 bpm 是做完 25 个深蹲该有的数，但没跟手表或者心率带对过，“这就是心动周期”是推断不是测量。相对真实心率的误差有多大，不知道。

一个人、一个房间、一条链路、一对天线。文献里能压到 1 bpm 的那些装置，硬件不是一个量级。

apt 源里的 PicoScenes 构建已经过期。会打印 `Current build will expire in -286 days`，然后 `Current PicoScenes build is expired`。日志功能还能用，但新装机拿到的就是一个过期二进制，而且源里没有更新的版本。

## 许可

代码 MIT，图 CC BY 4.0。
