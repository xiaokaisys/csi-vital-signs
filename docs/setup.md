# Setup

Host Kali 6.19, guest Ubuntu 22.04.5. Order that worked.

[中文](setup-zh.md)

## Passthrough

Card at `0000:00:14.3`. Check these first:

```
cat /sys/bus/pci/devices/0000:00:14.3/reset_method      -> flr
ls /sys/bus/pci/devices/0000:00:14.3/iommu_group
```

Here it's alone in group 10. That's the reason this works. CNVi parts usually share a group with something unmovable.

```xml
<hostdev mode='subsystem' type='pci' managed='yes'>
  <source><address domain='0x0000' bus='0x00' slot='0x14' function='0x3'/></source>
</hostdev>
```

Failed start can leave the card on vfio-pci. `virsh nodedev-reattach pci_0000_00_14_3`.

Host loses Wi-Fi while the VM runs. Fine here, uplink is ethernet.

## Kernel

22.04.5 gives you 6.8 now.

```
apt-get install -y linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
                   linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
apt-mark hold linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
               linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
```

Hold them or the next update takes Wi-Fi away.

## Firmware

```
iwlwifi-ma-b0-gf-a0-83.ucode   1753308
iwlwifi-ma-b0-gf-a0.pnvm         55092
```

Both to `/lib/firmware/`.

Missing PNVM, and the ucode still loads:

```
iwlwifi ...: PNVM data is missing, please install iwlwifi-ma-b0-gf-a0.pnvm
iwlwifi ...: 0x2010070D | PNVM_MISSING
iwlwifi ...: Failed to run INIT ucode: -5
```

`-5` on a passed-through device looks like IOMMU trouble. Cost an hour chasing vfio. Read the line above it.

Not in any distro any more. Oldest copy still up:

```
https://kernel.googlesource.com/pub/scm/linux/kernel/git/sailus/linux-firmware/\
+/1505c948fce8340f3a613360195c4f0cf2349e94/iwlwifi-ma-b0-gf-a0-83.ucode?format=TEXT
```

`?format=TEXT` is base64, `| base64 -d`. Same commit, `.pnvm` suffix.

## Modules

Eight `.ko` in the package. One is not enough:

```
iwlmvm: disagrees about version of symbol iwlwifi_mod_params
iwlmvm: Unknown symbol iwlwifi_mod_params (err -22)
```

```
cp <deb>/lib/modules/6.5.0-15-generic/updates/dkms/*.ko \
   /lib/modules/6.5.0-15-generic/updates/dkms/
depmod -a 6.5.0-15-generic
```

## Platform

EULA is debconf, defaults to no, no deletes `/usr/local/PicoScenes` and exits 1:

```
echo 'picoscenes-platform PicoScenes/accepted_license boolean true' | debconf-set-selections
```

postinst does `setcap ... $(echo $SHELL)`. `/bin/bash` is a symlink, setcap rejects it, dpkg leaves the package half configured. Change that line to `/usr/bin/bash`. It ends up giving bash `cap_net_admin`, which is the design, and worth knowing.

## Missing packages, all fatal

| | |
|---|---|
| JRE | `GetPhyPathMapping` fails, `array_status` prints `unrecoginized phyId`, platform finds no NIC |
| `iw` | `array_eval` floods `iw: command not found` |
| `net-tools` | `array_prepare_for_picoscenes` throws EBUSY (-16) at the freq step, because ifconfig was supposed to bring the interfaces down |
| `gdb` | platform exits, `Required bash command is missing: gdb` |

Not as root: `Don't run PicoScenes with root privilege!`. Needs `HOME` set or it dies on `std::string::_M_construct null not valid`.

## Check

```
$ array_status
PhyPath DEV PHY [MON] DEV_MacAddr [MON_MacAddr] [CF_Control] [BW] [CF] ProductName
5 wlp5s0 phy0 mon5 00:16:ea:12:34:56 2c:7b:a0:17:de:41 5180 80 5210 Intel Corporation

$ PicoScenes
[Frontend] [Info ]     1 compatible Wi-Fi COTS NICs are found.
```

First run crashes on purpose. Second works.

## When it wedges

```
iwlwifi ...: IWLMVM RxS data stops streaming...
```

Interface drops, scan returns EIO. Module reload doesn't clear it, state is in the device. VM restart does, via FLR. 65 s and 160 s captures fine, 190 s not.

## Capture

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

SIGINT to stop. SIGTERM loses the tail and the parser returns fewer frames than the header claims, silently.
