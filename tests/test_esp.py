"""Звук AVI в плеер ESP32 (ZiFi32): клиент esp.c дополнительного банка (страница
11) по SPI против модели ESP (протокол регистров и плеер, как test/espsim.py
espplay-wmf: поздний M2S, потерянный W_END, FREE), выбор приёмника звука
(avi_sound видеобанка) и просмотр ролика со звуком в ESP целиком.
"""
from pathlib import Path
import argparse
import struct
import sys
import unittest

import z80

import test_ftview as T

OP = dict(DETECT=0x41, START=0x42, STAGE=0x43, POLL=0x44, PAUSE=0x45, STOP=0x46, END=0x47)
# ESP_SHARED (esp.h): op, ok, fmt, param, ptr, len, state, err, staged, played
SHARED = struct.Struct('<BBBBHHBBHI')
ESP_FAR = 0xFFC0
WFX = 0xFF70
RET = 0x7000
ST_IDLE, ST_READY, ST_BUSY, ST_M2S = 0, 1, 2, 3
A_IDLE, A_WAIT, A_PLAY, A_DRAIN, A_ENDED = range(5)
IMA_WFX = struct.pack('<HHIIHHHH', 0x11, 1, 43000, 21574, 1024, 4, 2, 2041)
PCM8_WFX = struct.pack('<HHIIHHH', 1, 1, 22050, 22050, 1, 8, 0) + b'\0\0'


class Esp:
    """ESP на SPI: WR_REGS / RD_REGS / WR_DATA / W_END и плеер звука."""

    def __init__(self, present=True, audio=True, in_size=512 * 1024, busy_polls=2,
                 late_push=(), late_polls=70000, lost_wend=(), drain_per_state=4096, played=None):
        self.present, self.audio, self.in_size = present, audio, in_size
        self.busy_polls, self.late_push, self.late_polls = busy_polls, set(late_push), late_polls
        self.lost_wend, self.drain = set(lost_wend), drain_per_state
        self.fixed_played = played      # PLAYED (кадры звука) в состоянии; None — выданные байты
        self.regs = bytearray(64)
        self.cs = False
        self.out = bytearray()
        self.rd_ptr, self.rd_skip = None, 0
        self.busy_left = self.arm_in = 0
        self.armed = False
        self.data_rx = None
        self.pushes = self.wends = 0
        self.state, self.fmt, self.ring, self.played, self.end, self.paused = A_IDLE, 0, 0, 0, False, False
        self.streams = []
        self.cmds = []

    def port_in(self):
        if not self.present or not self.cs or self.rd_ptr is None:
            return 0xFF
        if self.rd_skip:
            self.rd_skip -= 1
            return 0xFF
        r = self.rd_ptr
        self.rd_ptr += 1
        if r == 1 and self.arm_in:
            self.arm_in -= 1
            if not self.arm_in:
                self.armed = True
                self.regs[1] = ST_M2S
            return self.regs[1]
        if r == 1 and self.busy_left:
            self.busy_left -= 1
            return ST_BUSY
        return self.regs[r & 63]

    def ctrl(self, v):
        on = v == 0x13
        if self.cs and not on:
            self.frame_end()
        if on and not self.cs:
            self.out = bytearray()
            self.rd_ptr = None
        self.cs = on

    def data(self, v):
        if not self.cs or not self.present:
            return
        self.out.append(v)
        if len(self.out) == 2 and self.out[0] == 2:
            self.rd_ptr, self.rd_skip = self.out[1], 2

    def frame_end(self):
        o = self.out
        if not o:
            return
        if o[0] == 1 and len(o) >= 2:
            for i, v in enumerate(o[2:]):
                self.regs[(o[1] + i) & 63] = v
            if o[1] == 0 and len(o) >= 3:
                self.command(o[2])
        elif o[0] == 3:
            self.data_rx = bytes(o[1:])
        elif o[0] == 7:
            k = self.wends
            self.wends += 1
            if k not in self.lost_wend:
                self.push_done()

    def status(self, s):
        self.regs[1] = s
        self.busy_left = self.busy_polls

    def put_state(self):
        struct.pack_into('<BBBBIIIII', self.regs, 0x10, self.state, self.fmt, 1, 1 if self.paused else 0,
                         self.in_size - self.ring, 22050,
                         self.played if self.fixed_played is None else self.fixed_played, 0, self.ring)

    def command(self, c):
        self.cmds.append(c)
        if not self.audio and 0x90 <= c <= 0x97:
            self.status(0x80)
            return
        if c == 0x90:
            self.fmt, self.state, self.ring, self.played, self.end = self.regs[2], A_WAIT, 0, 0, False
            self.paused = False
            self.streams.append(bytearray())
        elif c == 0x91:
            n = struct.unpack_from('<I', self.regs, 3)[0]
            if self.state not in (A_WAIT, A_PLAY) or self.end:
                self.put_state()
                self.status(0x82)
                return
            if not 0 < n <= 16384 or n > self.in_size - self.ring:
                self.put_state()
                self.status(0x84)
                return
            self.push_n = n
            k = self.pushes
            self.pushes += 1
            if k in self.late_push:
                self.arm_in = self.late_polls
                return
            self.armed = True
            self.regs[1] = ST_M2S
            self.busy_left = self.busy_polls
            return
        elif c == 0x92:
            self.end = True
        elif c == 0x94:
            self.paused = bool(self.regs[2])
        elif c == 0x96:
            self.state, self.ring = A_IDLE, 0
        elif c == 0x97:
            # декодер между двумя опросами отыгрывает часть буфера
            if self.state in (A_WAIT, A_PLAY) and not self.paused:
                d = min(self.ring, self.drain)
                self.ring -= d
                self.played += d
                if self.ring:
                    self.state = A_PLAY
                if self.end and not self.ring:
                    self.state = A_ENDED
        else:
            self.status(0x80)
            return
        self.put_state()
        self.status(ST_READY)

    def push_done(self):
        if not self.armed or self.data_rx is None:
            if not self.armed:
                self.data_rx = None
            return
        self.armed = False
        d = self.data_rx[:self.push_n]
        assert len(d) == self.push_n, 'PUSH: %d bytes sent, %d announced' % (len(self.data_rx), self.push_n)
        assert len(self.data_rx) == (self.push_n + 3) & ~3, 'PUSH of %d not padded to 4' % self.push_n
        self.streams[-1] += d
        self.ring += len(d)
        self.data_rx = None
        self.put_state()
        self.status(ST_READY)


def wav_header(wfx):
    ext = min(wfx[16], 2)
    return (b'RIFF\xF8\xFF\xFF\x7FWAVEfmt ' + bytes([18 + ext, 0, 0, 0]) + wfx[:16] + bytes([ext, 0]) +
            wfx[18:18 + ext] + b'data\xD0\xFF\xFF\x7F')


class AuxMachine:
    """Дополнительный банк настоящего FTVIEW.WMF: far_entry с ESP_SHARED в
    хвосте страницы буфера, данные STAGE — в той же странице с #C000."""

    def __init__(self, esp):
        self.cpu = z80.Z80Machine()
        payload = (T.OUT/'FTVIEW.WMF').read_bytes()[512 + T.BANK_OFFSET['aux']:][:16384]
        self.cpu.set_memory_block(0x8000, payload)
        self.s = T.symbols(T.OUT, 'aux')
        self.esp = esp
        self.cpu.set_input_callback(lambda port: esp.port_in() if port & 255 == 0x57 else 0xFF)
        self.cpu.set_output_callback(self.output)
        self.cpu.set_breakpoint(RET)

    def output(self, port, v):
        if port & 255 == 0x77:
            self.esp.ctrl(v)
        elif port & 255 == 0x57:
            self.esp.data(v)

    def op(self, name, fmt=0, param=0, ptr=0, length=0, wfx=None):
        m = self.cpu
        m.set_memory_block(ESP_FAR, SHARED.pack(OP[name], 0, fmt, param, 0xC000 + ptr, length, 0, 0, 0, 0))
        if wfx is not None:
            m.set_memory_block(WFX, wfx.ljust(20, b'\0'))
        m.sp = 0x5D00
        m.set_memory_block(m.sp, RET.to_bytes(2, 'little'))
        m.hl = ESP_FAR
        m.pc = self.s['_far_entry']
        ticks = 0
        while m.pc != RET:
            m.ticks_to_stop = 1_000_000
            m.run()
            # TMN (#6009): тик WC 50 Гц на каждые 280 000 тактов 14 МГц
            ticks += 1_000_000 - int.from_bytes(bytes(m._StateBase__ticks_to_stop), 'little')
            m.memory[0x6009] = ticks // 280_000 & 255
            assert ticks < 3_000_000_000, 'execution limit at %#x' % m.pc
        assert not self.esp.cs, 'ESP chip select left on'
        return SHARED.unpack_from(bytes(m.memory[ESP_FAR:ESP_FAR + SHARED.size]))


class Client(unittest.TestCase):
    """Клиент ESP банка 11 по SPI против модели."""

    def test_detect(self):
        for name, esp, want in (('no ESP', Esp(present=False), 0), ('no player', Esp(audio=False), 0),
                                ('player', Esp(), 1)):
            with self.subTest(name):
                self.assertEqual(AuxMachine(esp).op('DETECT')[1], want)

    def stream(self, fmt, wfx, pieces, esp, polls=6):
        data = bytes((i * 7 + 3) & 0xFF for i in range(sum(pieces)))
        m = AuxMachine(esp)
        m.cpu.set_memory_block(0xC000, data)
        self.assertEqual(m.op('START', fmt, wfx=wfx)[1], 1)
        m.op('PAUSE', param=0)
        pos = 0
        for n in pieces:
            self.assertEqual(m.op('STAGE', ptr=pos, length=n)[1], 1)
            m.op('POLL')
            pos += n
        for _ in range(polls):
            m.op('POLL')
        m.op('END')
        for _ in range(polls):
            r = m.op('POLL')
        self.assertEqual(esp.cmds[:2], [0x90, 0x94])
        self.assertFalse(esp.paused)
        self.assertEqual(bytes(esp.streams[-1]), (wav_header(wfx) if fmt == 1 else b'') + data)
        self.assertEqual(r[8], 0)              # ничего не осталось в кольце
        self.assertEqual(esp.cmds.count(0x92), 1)

    def test_streams(self):
        for name, fmt, wfx, pieces, esp, polls in (
                ('IMA ADPCM, 1 KB', 1, IMA_WFX, [1024] * 4, Esp(), 6),
                ('PCM8, odd pieces', 1, PCM8_WFX, [1, 3, 517, 1023, 2], Esp(), 6),
                ('over the ring end', 2, b'', [2600, 1, 2500, 777], Esp(), 6),
                ('small FREE', 2, b'', [2000, 2000, 2000], Esp(in_size=1500, drain_per_state=1000), 8),
                ('late M2S', 2, b'', [1000, 1000, 1000], Esp(late_push=(1,), late_polls=300), 6),
                ('lost W_END', 2, b'', [1000, 1000], Esp(lost_wend=(0,)), 6)):
            with self.subTest(name):
                self.stream(fmt, wfx, pieces, esp, polls)

    def test_full_ring_refuses_stage(self):
        m = AuxMachine(Esp(in_size=16))
        m.op('START', 2)
        self.assertEqual([m.op('STAGE', length=n)[1] for n in (4096, 1024, 1024)], [1, 1, 0])

    def test_played_in_bytes(self):
        # PLAYED ESP — в кадрах звука; плееру нужны байты потока: блок IMA
        # в 1024 байта — 2041 кадр.
        for frames, want in ((0, 0), (2041, 1024), (2041 * 5 + 1000, 1024 * 5 + 1000 * 1024 // 2041)):
            m = AuxMachine(Esp(played=frames))
            m.op('START', 1, wfx=IMA_WFX)
            self.assertEqual(m.op('POLL')[9], want)
        m = AuxMachine(Esp(played=12345))
        m.op('START', 2, wfx=struct.pack('<HHIIHHH', 1, 2, 22050, 88200, 4, 16, 0))
        self.assertEqual(m.op('POLL')[9], 12345 * 4)


class Sink(unittest.TestCase):
    """avi_sound видеобанка: куда идёт звук. Без ESP — как до него (PR #11)."""

    def sound(self, wfx, scale, rate, length, ss, esp, gs, frame=(64, 48)):
        m = T.Machine()
        m.set_frame(*frame)
        m.set('_avi_bytes', frame[0] * frame[1] * 2, 4)
        m.cpu.set_memory_block(WFX, wfx.ljust(20, b'\0'))
        m.set('_avi_a_scale', scale, 4); m.set('_avi_a_rate', rate, 4)
        m.set('_avi_a_len', length, 4); m.set('_avi_a_ss', ss, 4)
        m.set('_avi_pcm_rate', 0, 2); m.set('_avi_pcm_total', 0, 4)
        m.set('_gs_loaded', gs)
        m.cpu.memory[0xBFED] = 0x41 if esp else 1
        m.call('_avi_sound')
        return (m.cpu.a, m.get('_avi_sink'), m.get('_avi_align', 2),
                m.get('_avi_pcm_rate', 2), m.get('_avi_pcm_total', 4))

    def test_choice(self):
        pcm16 = struct.pack('<HHIIHHH', 1, 2, 11025, 44100, 4, 16, 0)
        big = (1024, 768)   # два кадра RGB565 заходят на кольцо FT812 (#C0000)
        for name, args, want in (
                ('PCM8, GS', (PCM8_WFX, 1, 22050, 1000, 1, 0, 1), (1, 1, 1, 22050, 1000)),
                ('PCM8, GS and ESP', (PCM8_WFX, 1, 22050, 1000, 1, 1, 1), (1, 1, 1, 22050, 1000)),
                ('PCM8, no GS', (PCM8_WFX, 1, 22050, 1000, 1, 0, 0), (1, 0, 1, 22050, 1000)),
                ('PCM8, no GS, ESP', (PCM8_WFX, 1, 22050, 1000, 1, 1, 0), (1, 2, 1, 22050, 1000)),
                ('PCM8 over GS rate', (struct.pack('<HHIIHHH', 1, 1, 44100, 44100, 1, 8, 0), 1, 44100, 1000, 1, 0, 1),
                 (1, 0, 1, 44100, 1000)),
                ('IMA, no ESP', (IMA_WFX, 1024, 21574, 10, 1024, 0, 1), (0, 0, 1, 0, 0)),
                ('IMA, ESP', (IMA_WFX, 1024, 21574, 10, 1024, 1, 1), (1, 2, 1024, 21574, 10240)),
                ('PCM16 stereo, ESP', (pcm16, 4, 44100, 500, 4, 1, 0), (1, 2, 4, 44100, 2000)),
                ('PCM16 over 64 KB/s', (struct.pack('<HHIIHHH', 1, 2, 44100, 176400, 4, 16, 0), 4, 176400, 500, 4, 1, 0),
                 (0, 0, 1, 0, 0)),
                ('no sample size', (IMA_WFX, 1024, 21574, 10, 0, 1, 0), (0, 0, 1, 0, 0))):
            with self.subTest(name):
                self.assertEqual(self.sound(*args), want)
        # Кадры на кольце FT812: PCM8 без GS — штатный PLAYVIDEO, с ESP — ESP.
        self.assertEqual(self.sound(PCM8_WFX, 1, 22050, 1000, 1, 0, 0, big)[0], 0)
        self.assertEqual(self.sound(PCM8_WFX, 1, 22050, 1000, 1, 1, 0, big)[:2], (1, 2))


class EspMachine(T.Machine):
    """Плеер с моделью ESP на SPI (#77 = #13 выбирает ESP)."""

    def __init__(self, *a, esp=None, **kw):
        self.esp = esp
        super().__init__(*a, **kw)

    def input(self, port):
        if port & 255 == 0x57 and self.esp.cs:
            return self.esp.port_in()
        return super().input(port)

    def output(self, port, value):
        if port & 255 == 0x77:
            self.esp.ctrl(value)
        if port & 255 == 0x57 and self.esp.cs:
            self.esp.data(value)
        else:
            super().output(port, value)


class Playback(unittest.TestCase):
    def test_seek_restarts_on_a_block(self):
        # Перемотка: новый поток ESP (START, заголовок WAV, пауза до первого
        # кадра) с начала блока звука: у IMA ADPCM своё состояние в заголовке
        # блока, поток с середины блока декодер не разберёт.
        for drop, want in ((0, 0), (1023, 0), (1024, 1024), (5000, 4096)):
            with self.subTest(drop=drop):
                esp = Esp()
                m = EspMachine(esp=esp)
                m.cpu.set_memory_block(WFX, IMA_WFX)
                m.set('_pcm_gs', 2); m.set('_avi_align', 1024, 2)
                m.set('_avi_pcm_total', 1 << 20, 4); m.set('_pcm_drop', drop, 4)
                m.cpu.memory[0xBFED] = 0x41
                m.call('_pcm_reset')
                self.assertEqual(m.get('_view_failed'), 0)
                self.assertEqual(m.get('_pcm_drop', 4), want)
                # pcm_reset сначала останавливает прежний поток (PAUSE 1).
                self.assertEqual(esp.cmds[-2:], [0x90, 0x94])
                self.assertTrue(esp.paused)


    def test_avi_sound_reaches_esp(self):
        # Ролик со звуком PCM8, GS нет, ESP есть: весь звук — в поток ESP
        # (заголовок WAV и байты чанков 01wb по порядку), FT812 звука не
        # получает; при выходе ESP останавливается.
        from avigen import make_avi
        data, audio = make_avi(40)[:2]
        esp = Esp(drain_per_state=2000)
        m = EspMachine(data, esp=esp)
        m.cpu.memory[0xBFED] = 0x41   # VDAC2 и плеер ESP найдены
        m.call('_show_avi', limit=400000)
        self.assertEqual(m.get('_view_failed'), 0, m.get('_fail_at'))
        self.assertEqual(m.get('_pcm_gs'), 2)
        self.assertEqual(len(esp.streams), 1)
        self.assertEqual(bytes(esp.streams[0]), wav_header(PCM8_WFX[:18]) + audio)
        self.assertFalse([a for a, d in m.writes if 0xC0000 <= a < 0xD0000])
        m.call('_view_cleanup')
        self.assertEqual(esp.cmds[-1], 0x96)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=T.OUT)
    args, rest = parser.parse_known_args()
    T.OUT = args.out
    unittest.main(argv=[sys.argv[0], *rest])
