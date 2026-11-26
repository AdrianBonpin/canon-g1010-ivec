#!/usr/bin/env python3
"""Reset a USB device: release usblp, USBDEVFS_RESET, re-bind."""
import os, sys, time, fcntl, glob, re, ctypes

def iface_path():
    for p in glob.glob('/sys/bus/usb/devices/*:*/ieee1284_id'):
        if 'Canon' in open(p).read():
            return p.replace('/ieee1284_id','').rsplit('/',1)[-1]
    return None

def devnode(iface):
    base = iface.split(':')[0]           # e.g. 1-2
    bus = open(f'/sys/bus/usb/devices/{base}/busnum').read().strip()
    num = open(f'/sys/bus/usb/devices/{base}/devnum').read().strip()
    return int(bus), int(num)

USBDEVFS_RESET = (0 << 30) | (ord('U') << 8) | 20

def main():
    iface = iface_path()
    if not iface:
        print('printer interface not found'); return 1
    base = iface.split(':')[0]
    bus, num = devnode(iface)
    node = f'/dev/bus/usb/{bus:03d}/{num:03d}'
    print(f'interface={iface} base={base} node={node}')

    # release kernel usblp driver
    try:
        with open('/sys/bus/usb/drivers/usblp/unbind','w') as f:
            f.write(iface); print('unbound usblp')
    except OSError as e:
        print(f'unbind: {e}')

    time.sleep(0.5)
    ok = False
    try:
        fd = os.open(node, os.O_RDWR)
        try:
            fcntl.ioctl(fd, USBDEVFS_RESET, 0)
            print('USBDEVFS_RESET ok')
            ok = True
        finally:
            os.close(fd)
    except OSError as e:
        print(f'reset ioctl: {e}')

    time.sleep(2.0)
    # re-bind
    try:
        with open('/sys/bus/usb/drivers/usblp/bind','w') as f:
            f.write(iface); print('re-bound usblp')
    except OSError as e:
        print(f'bind: {e}')
    time.sleep(1.0)
    print('lp devices:', glob.glob('/dev/usb/lp*'))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
