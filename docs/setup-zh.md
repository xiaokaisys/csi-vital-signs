# 环境搭建

宿主 Kali 6.19，guest Ubuntu 22.04.5。这是我跑通的顺序。

[English](setup.md)

## 直通

网卡在 `0000:00:14.3`。先看两样：

```
cat /sys/bus/pci/devices/0000:00:14.3/reset_method      -> flr
ls /sys/bus/pci/devices/0000:00:14.3/iommu_group
```

这台机器上它独占组 10，能通就靠这个。CNVi 设备一般会和别的设备并组，并上就没戏。

```xml
<hostdev mode='subsystem' type='pci' managed='yes'>
  <source><address domain='0x0000' bus='0x00' slot='0x14' function='0x3'/></source>
</hostdev>
```

启动失败会把网卡留在 vfio-pci 上，`virsh nodedev-reattach pci_0000_00_14_3` 拉回来。

VM 开着的时候宿主没 Wi-Fi。我这台上网走有线，不影响。

## 内核

22.04.5 现在给的是 6.8。

```
apt-get install -y linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
                   linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
apt-mark hold linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
               linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
```

不 hold 的话下次更新 Wi-Fi 就没了。

## 固件

```
iwlwifi-ma-b0-gf-a0-83.ucode   1753308
iwlwifi-ma-b0-gf-a0.pnvm         55092
```

都放 `/lib/firmware/`。

少了 PNVM，ucode 照样能加载：

```
iwlwifi ...: PNVM data is missing, please install iwlwifi-ma-b0-gf-a0.pnvm
iwlwifi ...: 0x2010070D | PNVM_MISSING
iwlwifi ...: Failed to run INIT ucode: -5
```

直通设备上出现 `-5` 看着就像 IOMMU 的问题。我在 vfio 上耗了一小时，回去读它上面那行才发现。

现在的发行版都不带了。还在的最老一份：

```
https://kernel.googlesource.com/pub/scm/linux/kernel/git/sailus/linux-firmware/\
+/1505c948fce8340f3a613360195c4f0cf2349e94/iwlwifi-ma-b0-gf-a0-83.ucode?format=TEXT
```

`?format=TEXT` 是 base64，`| base64 -d`。同一个 commit，后缀换 `.pnvm` 是另一个。

## 模块

包里八个 `.ko`。少一个就：

```
iwlmvm: disagrees about version of symbol iwlwifi_mod_params
iwlmvm: Unknown symbol iwlwifi_mod_params (err -22)
```

```
cp <deb>/lib/modules/6.5.0-15-generic/updates/dkms/*.ko \
   /lib/modules/6.5.0-15-generic/updates/dkms/
depmod -a 6.5.0-15-generic
```

## 平台

EULA 是 debconf 问题，非交互默认选否，选否会删掉 `/usr/local/PicoScenes` 然后 exit 1：

```
echo 'picoscenes-platform PicoScenes/accepted_license boolean true' | debconf-set-selections
```

postinst 跑 `setcap ... $(echo $SHELL)`。`/bin/bash` 是软链接，setcap 不认，dpkg 就把包装成半配置。那行改成 `/usr/bin/bash`。等于给 bash 加了 `cap_net_admin`，它本来就这么设计的，知道一下。

## 缺了就挂的包

| | |
|---|---|
| JRE | `GetPhyPathMapping` 失败，`array_status` 出 `unrecoginized phyId`，平台说没网卡 |
| `iw` | `array_eval` 刷 `iw: command not found` |
| `net-tools` | `array_prepare_for_picoscenes` 在改频那步报 EBUSY (-16)，本来该 ifconfig 把接口拉下来 |
| `gdb` | 平台退出，`Required bash command is missing: gdb` |

不能用 root：`Don't run PicoScenes with root privilege!`。还要有 `HOME`，否则死在 `std::string::_M_construct null not valid`。

## 确认

```
$ array_status
PhyPath DEV PHY [MON] DEV_MacAddr [MON_MacAddr] [CF_Control] [BW] [CF] ProductName
5 wlp5s0 phy0 mon5 00:16:ea:12:34:56 2c:7b:a0:17:de:41 5180 80 5210 Intel Corporation

$ PicoScenes
[Frontend] [Info ]     1 compatible Wi-Fi COTS NICs are found.
```

第一次运行故意崩一次，第二次正常。

## 卡死的时候

```
iwlwifi ...: IWLMVM RxS data stops streaming...
```

接口掉线，扫描返回 EIO。重载模块没用，状态在设备里，重启 VM 走 FLR 才清。65 秒、160 秒的采集没问题，190 秒那次没跑完。

## 采集

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

SIGINT 停。SIGTERM 会丢掉尾部，解析器拿到的帧比文件头写的少，还不报错。
