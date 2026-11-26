#!/usr/bin/env python3
"""
Canon PIXMA G1010 maintenance driver (IVEC, protocol 2).

Protocol reverse-engineered live against the printer:
  * device ID: MFG:Canon;CMD:BJRaster3,IVEC;...;CID:CA_BJR523_IJP;
  * jobID 00000002 = accepted;  00000001 = silently ignored
  * legacy BJL "@CLEANING=" text commands are discarded by this firmware

Usage:
  g1010.py status
  g1010.py nozzle | clean | deep-clean | flush
  g1010.py clean black|color      deep-clean black|color      flush black|color
  g1010.py roller | platen | align | reset-ink-counter
"""
import os, sys, time, select, re

DEV = '/dev/usb/lp0'
JID = '00000002'
X1 = '<?xml version="1.0" encoding="utf-8" ?>'
X2 = '<?xml version="1.0" encoding="utf-8"?>'
IV = 'xmlns:ivec="http://www.canon.com/ns/cmd/2008/07/common/"'
CL = '</ivec:param_set></ivec:contents></cmd>'
GROUPS = {'all': 'all', 'black': 'group1', 'color': 'group2'}

def startjob():
    return (f'{X1}<cmd {IV}><ivec:contents><ivec:operation>StartJob</ivec:operation>'
            f'<ivec:param_set servicetype="maintenance"><ivec:jobID>{JID}</ivec:jobID>'
            f'<ivec:bidi>0</ivec:bidi>'+CL).encode()

def operation(op, params):
    return (f'{X2}<cmd {IV}><ivec:contents><ivec:operation>{op}</ivec:operation>'
            f'<ivec:param_set servicetype="maintenance">{params}'
            f'<ivec:jobID>{JID}</ivec:jobID>'+CL).encode()

def endjob():
    return (f'{X1}<cmd {IV}><ivec:contents><ivec:operation>EndJob</ivec:operation>'
            f'<ivec:param_set servicetype="maintenance"><ivec:jobID>{JID}</ivec:jobID>'+CL).encode()

def build(op, params):
    return startjob() + operation(op, params) + endjob()

def job_for(args):
    cmd = args[0]
    grp = GROUPS.get(args[1], 'all') if len(args) > 1 else 'all'
    if cmd == 'nozzle':
        return build('TestPrint', '<ivec:type>nozzle_check</ivec:type>'), 'nozzle check'
    if cmd in ('clean', 'deep-clean', 'flush'):
        typ = {'clean': 'regular', 'deep-clean': 'deep', 'flush': 'choke'}[cmd]
        return (build('Cleaning', f'<ivec:inkgroup>{grp}</ivec:inkgroup><ivec:type>{typ}</ivec:type>'),
                f'{cmd} ({typ}, {grp})')
    if cmd in ('roller', 'platen'):
        return build('RollerCleaning', f'<ivec:type>{cmd}</ivec:type>'), f'{cmd} cleaning'
    if cmd == 'align':
        return build('TestPrint', '<ivec:type>half_auto_registration</ivec:type>'), 'head alignment'
    if cmd == 'reset-ink-counter':
        return build('Cleaning', '<ivec:inkgroup>all</ivec:inkgroup><ivec:type>inkcounterreset</ivec:type>'), 'ink counter reset'
    raise SystemExit(__doc__)

def opendev():
    return os.open(DEV, os.O_RDWR | os.O_NONBLOCK)

def read_doc(fd, timeout=3.0):
    buf = b''; end = time.time() + timeout; idle = 0
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.25)
        if not r:
            if buf:
                idle += 1
                if idle >= 3: break
            continue
        idle = 0
        try: d = os.read(fd, 8192)
        except BlockingIOError: continue
        except OSError: break
        if not d: break
        buf += d
        if b'</cmd>' in buf: break
    return buf

def write_all(fd, data):
    n = 0
    while n < len(data):
        try: n += os.write(fd, data[n:])
        except BlockingIOError: select.select([], [fd], [], 0.05)
    return n

def parse(b):
    s = b.decode('utf-8', 'replace').replace('\r', '')
    g = lambda k: (re.search(rf'<ivec:{k}>(.*?)</ivec:{k}>', s, re.S) or [None, ''])[1].strip()
    return {'op': g('operation'), 'resp': g('response'), 'detail': g('response_detail'),
            'status': g('status'), 'sd': g('status_detail'), 'code': g('current_support_code')}

def status():
    fd = opendev()
    try: return parse(read_doc(fd, 2.5))
    finally: os.close(fd)

def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print(__doc__); return 0
    if args[0] == 'status':
        s = status()
        print(f"status={s['status']} detail={s['sd'] or '-'} code={s['code'] or '-'} resp={s['resp']}")
        return 0
    payload, label = job_for(args)
    s = status()
    if s['status'] != 'idle':
        sys.stderr.write(f"refusing: printer is '{s['status']}' "
                         f"(detail={s['sd'] or '-'}, code={s['code'] or '-'}). Fix that first.\n")
        return 1
    if args[0] == 'flush' and '--yes' not in args:
        sys.stderr.write("'flush' = System Cleaning. Canon warns this consumes a LOT of ink\n"
                         "and can damage the head if the tanks are low. Re-run with --yes.\n")
        return 1
    fd = opendev()
    try:
        read_doc(fd, 1.0)                       # drain stale status
        n = write_all(fd, payload)
        print(f"sent {n} bytes -> {label}")
        time.sleep(0.4)
        read_doc(fd, 2.0)
    finally:
        os.close(fd)
    last = None
    for _ in range(600):  # up to ~30 min (system cleaning is slow)
        time.sleep(3)
        s = status()
        cur = (s['status'], s['sd'], s['code'])
        if cur != last:
            print(f"  status={s['status']} detail={s['sd'] or '-'} code={s['code'] or '-'}")
            last = cur
        if s['status'] == 'idle':
            print('done.')
            return 0
        if s['status'] == 'stopped':
            sys.stderr.write(f"printer STOPPED: support code {s['code'] or '?'} "
                             f"(detail={s['sd'] or '?'})\n")
            return 2
    sys.stderr.write('gave up waiting\n')
    return 3

if __name__ == '__main__':
    sys.exit(main())
