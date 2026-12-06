# 环境搭建

[English](setup.md)

宿主 Kali 6.19，guest Ubuntu 22.04.5。下面是我实际跑通的顺序，包括那些出错也不吭声的步骤。

一切的前提：PicoScenes 的驱动是闭源二进制，编译目标写死 `6.5.0-15-generic`，构建日期 20240210。换内核就加载不上。apt 源里就这一个驱动包。

## 直通

网卡在 `0000:00:14.3`。动手前先看两个东西：

```
$ cat /sys/bus/pci/devices/0000:00:14.3/reset_method
flr
$ ls /sys/bus/pci/devices/0000:00:14.3/iommu_group
```

这台机器上它独占 IOMMU 组 10，这是能通的根本原因。CNVi 设备一般会和别的设备并组，并上就跑不成。别默认。

```xml
<hostdev mode='subsystem' type='pci' managed='yes'>
  <source>
    <address domain='0x0000' bus='0x00' slot='0x14' function='0x3'/>
  </source>
</hostdev>
```

`managed='yes'` 让 libvirt 自己去解绑和恢复。启动失败的话网卡会卡在 vfio-pci 上，`virsh nodedev-reattach pci_0000_00_14_3` 拉回来。

VM 开着的时候宿主没有 Wi-Fi。我这台上网走有线，无所谓。

## 内核

22.04.5 现在默认 6.8。装上旧的然后 hold 住，不然下次更新就把 Wi-Fi 弄没了：

```
apt-get install -y linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
                   linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
apt-mark hold linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
               linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
```

## 固件

两个文件，第二个是坑。

```
iwlwifi-ma-b0-gf-a0-83.ucode   1,753,308 字节
iwlwifi-ma-b0-gf-a0.pnvm          55,092 字节
```

都放 `/lib/firmware/`。Ubuntu 自带的是 API 89，驱动不会往下兼容。

少了 PNVM，ucode 照样加载成功，然后：

```
iwlwifi ...: PNVM data is missing, please install iwlwifi-ma-b0-gf-a0.pnvm
iwlwifi ...: 0x2010070D | PNVM_MISSING
iwlwifi ...: Failed to run INIT ucode: -5
```

直通设备上出现 `-5`，看起来就是总线或者 IOMMU 的毛病。我在 vfio 上耗了一个小时才回去读它上面那行。

83 版现在哪个发行版都不带了，linux-firmware 的历史里还有：

```
https://kernel.googlesource.com/pub/scm/linux/kernel/git/sailus/linux-firmware/\
+/1505c948fce8340f3a613360195c4f0cf2349e94/iwlwifi-ma-b0-gf-a0-83.ucode?format=TEXT
```

`?format=TEXT` 返回的是 base64，`| base64 -d` 就行。同一路径把后缀换成 `.pnvm` 是另一个文件，在同一个 commit 里。

## 驱动模块

包里八个 `.ko`，全要。只拷 `iwlwifi.ko` 会看到：

```
iwlmvm: disagrees about version of symbol iwlwifi_mod_params
iwlmvm: Unknown symbol iwlwifi_mod_params (err -22)
```

网卡绑上了驱动但是没有接口，看不出所以然。

```
cp <deb>/lib/modules/6.5.0-15-generic/updates/dkms/*.ko \
   /lib/modules/6.5.0-15-generic/updates/dkms/
depmod -a 6.5.0-15-generic
```

## 平台安装

三处会出问题。

EULA 是 debconf 问题，非交互默认选“否”，选否会让 postinst 删掉 `/usr/local/PicoScenes` 然后 exit 1：

```
echo 'picoscenes-platform PicoScenes/accepted_license boolean true' | debconf-set-selections
```

接着 postinst 会跑 `setcap ... $(echo $SHELL)`。Ubuntu 上 `/bin/bash` 是软链接，setcap 不认，dpkg 就把包装成半配置状态。把那行改成 `/usr/bin/bash`。

顺带一提，这等于给 bash 加了 `cap_net_admin`。它的设计如此，但得知道。

## 文档里没写、缺了就挂的东西

| 缺什么 | 现象 |
|---|---|
| JRE | `GetPhyPathMapping` 报错，`array_status` 输出 `unrecoginized phyId`，平台说没有兼容网卡 |
| `iw` | `array_eval` 刷一屏 `iw: command not found`，产品名为空 |
| `net-tools` | `array_prepare_for_picoscenes` 在改频那步报 EBUSY (-16)，因为本来该由 ifconfig 把接口拉下来 |
| `gdb` | 平台直接退出：`Required bash command is missing: gdb` |

用普通用户跑，root 会被拒：`Don't run PicoScenes with root privilege!`。另外必须设 `HOME`，否则在打印任何有用信息之前就死在 `std::string::_M_construct null not valid`。

## 确认

```
$ array_status
PhyPath DEV PHY [MON] DEV_MacAddr [MON_MacAddr] [CF_Control] [BW] [CF] ProductName
5 wlp5s0 phy0 mon5 00:16:ea:12:34:56 2c:7b:a0:17:de:41 5180 80 5210 Intel Corporation

$ PicoScenes
[Frontend] [Info ]     1 compatible Wi-Fi COTS NICs are found.
```

第一次运行会故意崩一次，第二次正常。

## 不稳定

长采集有时会在固件里把 CSI 流跑死：

```
iwlwifi ...: IWLMVM RxS data stops streaming...
```

之后接口掉线，扫描返回 EIO。重载模块没用，状态在设备里。重启 VM 走 FLR 才能清掉。65 秒和 160 秒的采集都正常，190 秒那次没跑完。

## 采集

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

用 SIGINT 停，别用 SIGTERM。SIGTERM 会把文件尾部丢掉，解析器拿到的帧数比文件头写的少，而且不报错。
