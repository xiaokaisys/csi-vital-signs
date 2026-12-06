# 一张网卡读 CSI 生命体征

AX211 直通进 KVM 虚拟机，手机当 AP，从 CSI 里读呼吸和心率。没有 SDR。

[English](README.md)

## 要求

- guest 内核 `6.5.0-15-generic`。PicoScenes 的驱动只编了这一个，闭源，改不了。
- 固件 API 83，外加配套的 PNVM。Ubuntu 带的是 89。两个文件现在的发行版都没有了，链接在 docs/setup-zh.md。
- 驱动 deb 里八个 `.ko` 全要。只拷 `iwlwifi.ko` 的结果是网卡绑上了驱动但没有接口。

剩下的步骤，包括那些静默失败的，见 [docs/setup-zh.md](docs/setup-zh.md)。

## 呼吸

两次采集，同一个链路，约 90 帧/秒，1001 子载波，4 路流。

```
自然呼吸       0.1502 Hz   9.0 次/分   峰/中位 415
4 秒周期      0.2503 Hz  15.0 次/分   峰/中位 233
```

让人改节奏，峰跟着走，另一频点的泄漏低 23–59 倍。![呼吸](figures/breath_compare.png)

## 心率

160 秒。静坐 60 秒，25 个深蹲，再坐回去。

```
83.8 bpm   峰/中位 31.2   置换 p=0.001   Holm p=0.006
```

同一套代码跑三个对照：

```
呼吸带，9 次/分那次     SNR 77.3   p=0.001
呼吸带，屏气那次        SNR  2.8   p=0.93
心跳带，屏气那次        SNR  7.3   p=0.35
```

前 80 秒单独算是 84.0。十个互不相交的子载波组里三组能单独通过，都在 83.5–86.4。![心率](figures/hr_final.png)

## 不行的

**屏气。** p=0.35。人体挡在收发之间这个链路要掉 7 dB 左右，静息心率又低，就没了。

**6 GHz。** 能切到 5955，`array_prepare_for_picoscenes` 干净返回。这里没有 6E 的 AP，一帧没采到。调谐确认了，感知没验证。

**子载波一致。** 共模干扰一样能给出十个互相一致的组。为一个 62.7 bpm 的数搭进去两天，就是这个东西。写在 [docs/results-zh.md](docs/results-zh.md)。

## 目录

```
code/gexec.py, guest_pull.py   走 qemu-guest-agent 驱动 guest
code/hr_paper.py               Sensors 2024 那套流程
code/paper_validation.py       固定方案，直接打表
data/                          两段小的环境采集
docs/                          搭建记录、验证报告
```

## 跑

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
python code/paper_validation.py
```

解析结果第一次跑会缓存到 `/mnt/vault/csi_cache`。停采集用 SIGINT，SIGTERM 会截断文件而且解析器不吭声。

## 缺陷

没有心率真值。83.8 是深蹲之后该有的数，没跟手表对过。误差是未知，不是“大概 1 bpm”。

apt 源里的 PicoScenes 构建过期了，`-286 days`。日志还能用，新装机拿到的就是这个，源里没有更新的。

代码 MIT，图 CC BY 4.0。
