# Setup

[中文](setup-zh.md)

Host Kali 6.19, guest Ubuntu 22.04.5. What follows is the order that worked, including the steps that fail without saying so.

The constraint driving everything: the PicoScenes driver is a closed binary built against `6.5.0-15-generic` on 20240210. No other kernel will load it. The apt repo carries exactly one driver package.

## Passthrough

Card is at `0000:00:14.3`. Two things to check before trying:

```
$ cat /sys/bus/pci/devices/0000:00:14.3/reset_method
flr
$ ls /sys/bus/pci/devices/0000:00:14.3/iommu_group
```

On this laptop it is alone in IOMMU group 10, which is why this works at all. CNVi devices usually share a group with something that can't be moved. Don't assume.

```xml
<hostdev mode='subsystem' type='pci' managed='yes'>
  <source>
    <address domain='0x0000' bus='0x00' slot='0x14' function='0x3'/>
  </source>
</hostdev>
```

`managed='yes'` lets libvirt do the unbind and the rebind. If the domain fails to start the card can be left on vfio-pci, in which case `virsh nodedev-reattach pci_0000_00_14_3` and move on.

Host Wi-Fi disappears while the VM runs. Here the uplink is ethernet so it didn't matter.

## Kernel

22.04.5 defaults to 6.8 now. Install the old one and hold it or the next update takes Wi-Fi away:

```
apt-get install -y linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
                   linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
apt-mark hold linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
               linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
```

## Firmware

Two files, and the second one is the trap.

```
iwlwifi-ma-b0-gf-a0-83.ucode   1,753,308 bytes
iwlwifi-ma-b0-gf-a0.pnvm          55,092 bytes
```

Both go to `/lib/firmware/`. Ubuntu has API 89 and the driver will not fall back.

Without the PNVM the ucode loads fine and then:

```
iwlwifi ...: PNVM data is missing, please install iwlwifi-ma-b0-gf-a0.pnvm
iwlwifi ...: 0x2010070D | PNVM_MISSING
iwlwifi ...: Failed to run INIT ucode: -5
```

`-5` on a passed-through device reads like a bus or IOMMU problem. It cost an hour on vfio before I read the line above it.

The 83 ucode is gone from every current distro. Still in the linux-firmware history:

```
https://kernel.googlesource.com/pub/scm/linux/kernel/git/sailus/linux-firmware/\
+/1505c948fce8340f3a613360195c4f0cf2349e94/iwlwifi-ma-b0-gf-a0-83.ucode?format=TEXT
```

`?format=TEXT` returns base64, so `| base64 -d`. Same path with `.pnvm` on the end for the other file. Both are in the same commit.

## Driver modules

The package ships eight `.ko` and you need all of them. Copying only `iwlwifi.ko` gets you:

```
iwlmvm: disagrees about version of symbol iwlwifi_mod_params
iwlmvm: Unknown symbol iwlwifi_mod_params (err -22)
```

Card bound, no interface, no obvious cause.

```
cp <deb>/lib/modules/6.5.0-15-generic/updates/dkms/*.ko \
   /lib/modules/6.5.0-15-generic/updates/dkms/
depmod -a 6.5.0-15-generic
```

## Platform

Three things go wrong here.

The EULA is a debconf question, defaults to no, and saying no makes the postinst delete `/usr/local/PicoScenes` and exit 1:

```
echo 'picoscenes-platform PicoScenes/accepted_license boolean true' | debconf-set-selections
```

The postinst runs `setcap ... $(echo $SHELL)`. `/bin/bash` is a symlink on Ubuntu and setcap won't touch those, so dpkg leaves the package half configured. Point that line at `/usr/bin/bash`.

It does set `cap_net_admin` on bash. That is what it is, but know about it.

## Things that aren't in the docs and are fatal

| missing | what you see |
|---|---|
| a JRE | `GetPhyPathMapping` dies, `array_status` says `unrecoginized phyId`, platform says no compatible NIC |
| `iw` | `array_eval` floods `iw: command not found`, product name blank |
| `net-tools` | `array_prepare_for_picoscenes` fails at the frequency step with EBUSY (-16), because ifconfig was going to be the thing that brought the interfaces down |
| `gdb` | platform exits with `Required bash command is missing: gdb` |

Run as a normal user, not root: `Don't run PicoScenes with root privilege!`. It also needs `HOME`, or it dies on `std::string::_M_construct null not valid` before printing anything useful.

## Check

```
$ array_status
PhyPath DEV PHY [MON] DEV_MacAddr [MON_MacAddr] [CF_Control] [BW] [CF] ProductName
5 wlp5s0 phy0 mon5 00:16:ea:12:34:56 2c:7b:a0:17:de:41 5180 80 5210 Intel Corporation

$ PicoScenes
[Frontend] [Info ]     1 compatible Wi-Fi COTS NICs are found.
```

First run crashes on purpose. Second run works.

## Instability

Long captures sometimes end with the CSI stream dying inside the firmware:

```
iwlwifi ...: IWLMVM RxS data stops streaming...
```

After that the interface drops and scanning returns EIO. Reloading the module doesn't help, the state is in the device. Restart the VM and FLR clears it. 65 s and 160 s runs were fine, a 190 s one wasn't.

## Capturing

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

Stop with SIGINT, not SIGTERM. SIGTERM leaves the tail of the file unwritten, and the parser then returns fewer frames than the header claims without complaining.
