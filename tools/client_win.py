#!/usr/bin/env python3
"""Windows pyserial adapter for the official fpvOS USB CDC updater protocol."""
import argparse
import hashlib
import json
import struct
import sys
import time
import zlib
from pathlib import Path

import serial
import serial.tools.list_ports

sys.path.insert(0, str(Path(__file__).resolve().parent))
from board_profile import read_profile
def get_profile(name):
    return read_profile(Path(__file__).resolve().parent / f'{name}-profile.json')

HEADER = struct.Struct('<IHHHHIHHIIII')
DESTINATION = '/tmp/pc/fpvos.fwu'
VERIFY_DESTINATION = '/tmp/pc/fpvos.verify'


def packet(command, data=b'', sequence=1):
    header = bytearray(HEADER.pack(0x4152544f, 0xcdc, 1, 0, 0xabcd,
                                  command, 2, 0, len(data), sequence, 0, 0))
    struct.pack_into('<I', header, 32, zlib.crc32(header + data))
    return bytes(header) + data


def find_fpvos_port(board):
    vid = int(board['usb_identity'][0], 16)
    pid = int(board['usb_identity'][1], 16)
    want_ser = board['usb_identity'][2].lower()
    for p in serial.tools.list_ports.comports():
        if p.vid == vid and p.pid == pid:
            ser = (p.serial_number or '').lower()
            if not want_ser or ser == want_ser:
                return p.device
    return None


class WinClient:
    def __init__(self, ser, board, timeout=30):
        self.ser = ser
        self.board = board
        self.timeout = timeout
        self.sequence = 1

    def exact(self, length, deadline):
        buf = bytearray()
        while len(buf) < length:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError('USB response timeout')
            self.ser.timeout = min(rem, 1.0)
            chunk = self.ser.read(length - len(buf))
            if chunk:
                buf.extend(chunk)
        return bytes(buf)

    def _write_all(self, data, deadline):
        mv = memoryview(data)
        off = 0
        total = len(mv)
        while off < total:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError('USB write timeout')
            self.ser.write_timeout = min(rem, 5.0)
            sent = self.ser.write(mv[off:min(off + 16384, total)])
            if not sent:
                raise TimeoutError('USB write stalled')
            off += sent
        self.ser.flush()

    def exchange(self, command, data=b'', limit=4096):
        seq = self.sequence
        self.sequence += 1
        req = packet(command, data, seq)
        deadline = time.monotonic() + self.timeout
        self._write_all(req, deadline)
        header = self.exact(36, deadline)
        fields = HEADER.unpack(header)
        if (fields[:3] != (0x4152544f, 0xcdc, 2) or fields[5] != command or
                fields[6] != 2 or fields[9] != seq or fields[8] > limit):
            raise ValueError(f'invalid/mismatched response header: {fields}')
        body = self.exact(fields[8], deadline)
        blank = bytearray(header)
        struct.pack_into('<I', blank, 32, 0)
        if zlib.crc32(bytes(blank) + body) != fields[-1]:
            raise ValueError('response CRC mismatch')
        return body

    def ack(self, command, data=b''):
        body = self.exchange(command, data)
        data_ack = command in (0x74, 0x75)
        if len(body) != (80 if data_ack else 68):
            raise ValueError(f'invalid ACK size: {len(body)}')
        offset = 12 if data_ack else 0
        status = struct.unpack_from('<i', body, offset)[0]
        detail = body[offset+4:].split(b'\0')[0].decode(errors='replace')
        if status:
            raise ValueError(f'receiver rejected 0x{command:02x}: {detail}')
        return body

    def info(self):
        body = self.exchange(0x3c)
        if len(body) != 300:
            raise ValueError('invalid device info')
        text = lambda off, n: body[off:off+n].split(b'\0')[0].decode(errors='replace')
        res = dict(device=text(36, 64), hardware=text(200, 32), sdk=text(4, 32),
                   detail=text(236, 64), firmware=text(104, 64),
                   chunk_limit=struct.unpack_from('<I', body)[0],
                   cpu_temp=struct.unpack_from('<i', body, 100)[0],
                   unit_tree=text(68, 32))
        if res['device'] != 'fpvOS updater' or res['hardware'] != self.board['hardware']:
            raise ValueError(f'board mismatch: {res}')
        return res

    def clean(self):
        reply = self.ack(3, b'clean'.ljust(32, b'\0'))
        return reply[4:].startswith(b'rebooting into ')

    def transfer(self, source: Path, install=False):
        payload = source.read_bytes()
        info = self.info()
        self.ack(0x72)
        dest = DESTINATION if install else VERIFY_DESTINATION
        meta = struct.pack('<64sii128s128s', hashlib.md5(payload).hexdigest().encode(),
                           len(payload), 1, dest.encode(), b'host')
        self.ack(0x73, meta)
        chunk = min(info['chunk_limit'], 64 * 1024)
        cur = 0
        last_pct = -1
        for off in range(0, len(payload), chunk):
            part = payload[off:off+chunk]
            reply = self.ack(0x74, part)
            cur += len(part)
            if struct.unpack_from('<II', reply, 4) != (cur, len(payload)):
                raise ValueError('receiver byte-count mismatch')
            pct = cur * 100 // len(payload)
            if pct >= last_pct + 10 or cur == len(payload):
                print(f'Upload: {pct}% ({cur}/{len(payload)} B)', flush=True)
                last_pct = pct
        self.ack(0x75)
        deadline = time.monotonic() + 600
        last_msg = ''
        while True:
            body = self.exchange(0x76)
            progress, state = struct.unpack_from('<Ii', body)
            detail = body[8:].split(b'\0')[0].decode(errors='replace')
            msg = f'State {state} ({progress}%): {detail}'
            if msg != last_msg:
                print(msg, flush=True)
                last_msg = msg
            if state < 0:
                raise RuntimeError(f'update failed ({state}): {detail}')
            if state == (4 if install else 2):
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f'update timed out: {detail}')
            time.sleep(0.5)
        return dict(bytes=cur, sha256=hashlib.sha256(payload).hexdigest(),
                    progress=progress, state=state, detail=detail, installed=install)


def open_client(board, port=None):
    dev = port or find_fpvos_port(board)
    if not dev:
        raise FileNotFoundError('fpvOS USB CDC port not found')
    ser = serial.Serial(dev, baudrate=115200, timeout=1.0, write_timeout=30.0)
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    return ser, WinClient(ser, board)


def reconnect(board, clean=False, image_hash=None, timeout=180):
    deadline = time.monotonic() + timeout
    last_err = 'waiting for USB'
    while time.monotonic() < deadline:
        time.sleep(1.5)
        ser = None
        try:
            ser, cli = open_client(board)
            info = cli.info()
            if clean and info['detail'] != 'clean RAM mode':
                raise ValueError(f"still in {info['detail']}")
            if image_hash and info['firmware'] != image_hash:
                raise ValueError(f"firmware {info['firmware']} != {image_hash}")
            return ser, cli, info
        except Exception as e:
            last_err = str(e)
            if ser:
                try:
                    ser.close()
                except Exception:
                    pass
    raise TimeoutError(f'reconnect failed: {last_err}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--board', default='p1-gnd')
    ap.add_argument('command', choices=['info', 'verify', 'install', 'reboot'])
    ap.add_argument('package', nargs='?', type=Path)
    ap.add_argument('--no-reboot', action='store_true')
    args = ap.parse_args()
    board = dict(get_profile(args.board), name=args.board)
    ser, cli = open_client(board)
    try:
        info = cli.info()
        if args.command == 'info':
            print(json.dumps(info, indent=2))
            return
        if args.command == 'reboot':
            cli.ack(3, b'reboot'.ljust(32, b'\0'))
            print('Reboot requested', flush=True)
            return
        print('Current device:', info['sdk'], '| detail:', info['detail'], flush=True)
        if cli.clean():
            print('Rebooting goggles into clean RAM mode...', flush=True)
            ser.close()
            ser = None
            ser, cli, info = reconnect(board, clean=True)
            print('Reconnected in clean RAM mode!', flush=True)
        installing = (args.command == 'install')
        res = cli.transfer(args.package, install=installing)
        if installing and not args.no_reboot:
            print('Requesting reboot into new fpvOS BlakMod...', flush=True)
            cli.ack(3, b'reboot'.ljust(32, b'\0'))
            ser.close()
            ser = None
            ser, cli, info = reconnect(board, image_hash=res['sha256'])
            res['boot_verified'] = True
            res['fpvos_version'] = info['sdk']
        print(json.dumps(res, indent=2))
    finally:
        if ser:
            ser.close()


if __name__ == '__main__':
    main()
