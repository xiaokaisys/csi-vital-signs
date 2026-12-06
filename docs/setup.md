# Environment

Host: Kali rolling, kernel 6.19. Guest: Ubuntu 22.04.5, kernel 6.5.0-15-generic.

The short version is that you need the guest to run the exact kernel the PicoScenes driver package was compiled against. As of this writing the apt repo only carries `picoscenes-driver-modules-6.5.0-15-generic`, built on 20240210. No other kernel works, and the driver is closed so you cannot rebuild it.

## 1. Pass the card through

The AX211 sits at `0000:00:14.3`. Check that it is alone in its IOMMU group and that it reports FLR support, because without FLR the passthrough is unreliable:

```
$ ls /sys/bus/pci/devices/0000:00:14.3/ | grep -E 'reset|iommu'
iommu_group
reset
reset_method
$ cat /sys/bus/pci/devices/0000:00:14.3/reset_method
flr
```

On this laptop the card is alone in group 10, which is why this works at all. Do not assume that holds on other machines.

Domain XML fragment, the rest is a normal q35 VM:

```xml
<hostdev mode='subsystem' type='pci' managed='yes'>
  <source>
    <address domain='0x0000' bus='0x00' slot='0x14' function='0x3'/>
  </source>
</hostdev>
```

`managed='yes'` makes libvirt unbind iwlwifi and bind vfio-pci at start, and rebind on stop. If the domain fails to start, the card can be stuck on vfio-pci; `virsh nodedev-reattach pci_0000_00_14_3` puts it back.

The host loses Wi-Fi for as long as the VM runs. On this machine the uplink is ethernet, so that was fine.

## 2. Kernel

Ubuntu 22.04.5 ships 6.8 by default. You need to install 6.5.0-15 explicitly and hold it:

```
apt-get install -y linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
                   linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
apt-mark hold linux-image-6.5.0-15-generic linux-headers-6.5.0-15-generic \
               linux-modules-6.5.0-15-generic linux-modules-extra-6.5.0-15-generic
```

## 3. Firmware

The driver wants firmware API 83. A current Ubuntu carries API 89 and the driver will not fall back to it.

```
iwlwifi-ma-b0-gf-a0-83.ucode     1,753,308 bytes
iwlwifi-ma-b0-gf-a0.pnvm            55,092 bytes
```

Both files go in `/lib/firmware/`. The PNVM is not optional. Without it the ucode loads and then the driver dies with:

```
iwlwifi ...: PNVM data is missing, please install iwlwifi-ma-b0-gf-a0.pnvm
iwlwifi ...: 0x2010070D | PNVM_MISSING
iwlwifi ...: Failed to run INIT ucode: -5
```

That `-5` looks exactly like a passthrough or IOMMU problem and will send you down the wrong path for an hour. Read the lines above it.

The 83 ucode is no longer in any current distro. It is still reachable in the linux-firmware history at:

```
https://kernel.googlesource.com/pub/scm/linux/kernel/git/sailus/linux-firmware/+/1505c948fce8340f3a613360195c4f0cf2349e94/iwlwifi-ma-b0-gf-a0-83.ucode?format=TEXT
```

The response is base64, so pipe through `base64 -d`. Same path with `.pnvm` gives the matching PNVM.

## 4. Driver modules

The driver package ships eight `.ko` files and all of them need to be in place, not just `iwlwifi.ko`. If you copy only the one, the next module to load complains:

```
iwlmvm: disagrees about version of symbol iwlwifi_mod_params
iwlmvm: Unknown symbol iwlwifi_mod_params (err -22)
```

which leaves you with a card that is bound to the driver but has no interface.

```
cp <deb-extracted>/lib/modules/6.5.0-15-generic/updates/dkms/*.ko \
   /lib/modules/6.5.0-15-generic/updates/dkms/
depmod -a 6.5.0-15-generic
```

## 5. Platform install

The postinst has a few rough edges.

The EULA is a debconf question and defaults to declined in a non-interactive install, which makes the postinst delete `/usr/local/PicoScenes` and exit 1:

```
echo 'picoscenes-platform PicoScenes/accepted_license boolean true' | debconf-set-selections
```

The postinst then runs `setcap ... $(echo $SHELL)`. On Ubuntu `/bin/bash` is a symlink and setcap refuses those, so dpkg leaves the package half configured. Patching that line to point at `/usr/bin/bash` is enough.

Note that this sets `cap_net_admin` on bash, which is what it is, and is worth knowing before running it anywhere that matters.

## 6. Runtime dependencies

Not listed in the docs, all of them fatal:

| missing | symptom |
|---|---|
| `java` (any JRE) | `GetPhyPathMapping` fails, `array_status` prints `unrecoginized phyId`, platform reports no compatible NIC |
| `iw` | `array_eval` spews `iw: command not found`, product name missing |
| `net-tools` | `array_prepare_for_picoscenes` fails at the frequency step with EBUSY (-16), because ifconfig is what brings the interfaces down and it is not there |
| `gdb` | platform exits with `Required bash command is missing: gdb` |

Run the platform as a normal user. As root it refuses: `Don't run PicoScenes with root privilege!`. It also needs `HOME` set, otherwise it dies on `std::string::_M_construct null not valid` before printing anything useful.

## 7. Check

```
$ array_status
PhyPath DEV PHY [MON] DEV_MacAddr [MON_MacAddr] [CF_Control] [BW] [CF] ProductName
5 wlp5s0 phy0 mon5 00:16:ea:12:34:56 2c:7b:a0:17:de:41 5180 80 5210 Intel Corporation

$ PicoScenes
[Frontend] [Info ]     1 compatible Wi-Fi COTS NICs are found.
```

The first run is supposed to crash with `This is a scheduled crash if you have just installed PicoScenes`. Run it again.

## 8. Known instability

Short captures are fine, long ones sometimes end with the CSI stream stopping inside the firmware:

```
iwlwifi ...: IWLMVM RxS data stops streaming...
```

After that the interface goes down and a scan returns EIO. Reloading the module does not clear it, because the state lives in the device. A VM restart resets the card through FLR, which does clear it. Two captures of 65 s and 160 s completed without trouble; a second 190 s attempt did not.

## 9. Acquisition

Inside the guest, with the phone hotspot connected and a ping keeping frames flowing:

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

Send SIGINT to stop rather than SIGTERM, otherwise the tail of the file is not written and the parser silently returns fewer frames than the header claims.
