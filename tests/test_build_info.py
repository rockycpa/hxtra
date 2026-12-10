"""tools/features/build_info.py and src/m4/build_info.s: the reply an editor gets to command 0x50, packed when the firmware is
built, with each setting's value read when asked; the command's registration; and the build on the stock firmware."""
import os
import struct

import msgpack
import pytest

import features


def unpack(data):
    """The reply as an editor reads it: Line 6's strings, NUL-terminated, as text."""
    def clean(v):
        if isinstance(v, bytes):
            assert v.endswith(b'\0'), v
            return v[:-1].decode()
        if isinstance(v, list):
            return [clean(x) for x in v]
        if isinstance(v, dict):
            return {clean(k): clean(x) for k, x in v.items()}
        return v
    return clean(msgpack.unpackb(data, raw=True, strict_map_key=False))
import patch_amp as pa
import patch_menu as pm
import usb_commands
from features import build_info as bi

MOD = 0x28e60000
REGISTER, NO_PARAMS, USB_REPLY = 0x28e165f0, 0x28e19205, 0x28e15b30
STREAM, REQ = 0x28840000, 0x28841000
REQ_BYTES = 0x28842000
VIRT_SET = 0x28d00101                # the virtual settings engine's store, stubbed
SETTINGS = [('setlists.enabled', 0xf9, 1, 0), ('tuner.activation', 0xe0, 1, 0), ('dsp_meter.total', 0xd3, 2, 0)]


def test_the_command_is_claimed():
    assert usb_commands.by_feature()['build_info'] == bi.usb_commands.by_feature()['build_info'] == 0x50
    assert 0x50 in usb_commands.FREE


@pytest.mark.parametrize('names', [[], ['bpm', 'setlists'], [f'feature_{n}' for n in range(20)]])
def test_the_packed_reply_is_messagepack_with_zero_values(names):
    data, slots = bi.reply(names, 3, SETTINGS)
    assert unpack(data) == \
        {0: bi.VERSION, 1: names, 2: 3, 3: {name: 0 for name, *_ in SETTINGS},
         4: {name: [pid, top] for name, pid, top, _ in SETTINGS}}
    assert [(pid, top, default) for _, pid, top, default in slots] == [s[1:] for s in SETTINGS]
    assert all(data[o - 1] == 0xce for o, *_ in slots)


class Info:
    """build_info.s in the M4 with the settings getter and the reply writer modelled."""

    def __init__(self, m4emu, names, nam, settings, values):
        code, self.sym = m4emu.assemble('src/m4/build_info.s', features.load(), {}, virt_set=VIRT_SET,
                                        inc={'usb.inc': usb_commands.inc('build_info'), 'info.inc': bi.info_inc(names, nam, settings)})
        self.m = m = m4emu.M4(code, MOD)
        self.values, self.replies = values, []

        def get(m):
            pid = m.reg('r0')
            if pid in self.values:
                m.u32(m.reg('r1') + 4, self.values[pid])
                m.reg('r0', 0)
            else:
                m.reg('r0', 0xffffffff)

        def reply(m):
            self.replies.append((m.reg('r0'), m.reg('r1'), m.reg('r2'), bytes(m.read(m.reg('r3'), m.stack_args(1)[0]))))
            m.reg('r0', 0)

        def virt_set(m):
            self.values[m.reg('r0')] = m.reg('r1')
            self.set.append((m.reg('r0'), m.reg('r1')))
            m.reg('r0', 0)

        self.set = []
        m.stub(VIRT_SET, virt_set)
        m.stub(pm.STOMP_MENU.get, get)
        m.stub(USB_REPLY, reply)
        m.stub(REGISTER, lambda m: m.reg('r0', 0))

    def call(self, params, seq):
        """The command's own answer, the request holding params' MessagePack bytes."""
        self.m.write(REQ_BYTES, params)
        self.m.write(REQ, struct.pack('<III', REQ_BYTES, len(params), 0))
        self.m.write(REQ + 0xc, struct.pack('<H', seq))
        self.replies.clear()
        return self.m.call(MOD + self.sym['build_info_cmd'], STREAM, REQ)

    def ask(self, seq=0x77, params=bytes([0xc0])):
        self.call(params, seq)
        (stream, s, status, data), = self.replies
        assert (stream, s, status) == (STREAM, seq, 0)
        return unpack(data)


def test_register_adds_the_command_with_no_parameters(m4emu):
    info = Info(m4emu, [], 0, [], {})
    info.m.call(MOD + info.sym['build_info_register'])
    (cmd, desc, _, _), = info.m.calls(REGISTER)
    assert cmd == 0x50
    assert struct.unpack('<3I', info.m.read(desc, 12)) == (MOD + info.sym['build_info_cmd'] | 1, NO_PARAMS | 1, 0)


def test_the_reply_reads_each_setting_when_asked(m4emu):
    info = Info(m4emu, ['dsp_meter', 'setlists', 'tuner'], 2, SETTINGS, {0xf9: 1, 0xe0: 1, 0xd3: 2})
    assert info.ask() == {0: 1, 1: ['dsp_meter', 'setlists', 'tuner'], 2: 2,
                          3: {'setlists.enabled': 1, 'tuner.activation': 1, 'dsp_meter.total': 2},
                          4: {'setlists.enabled': [0xf9, 1], 'tuner.activation': [0xe0, 1], 'dsp_meter.total': [0xd3, 2]}}
    info.values[0xf9] = 0
    assert info.ask(seq=0x78)[3]['setlists.enabled'] == 0, 'Setlists turned Off on the unit'


def test_an_unset_or_out_of_range_setting_reads_as_its_default(m4emu):
    info = Info(m4emu, ['dsp_meter'], 0, [('dsp_meter.total', 0xd3, 2, 1), ('tuner.activation', 0xe0, 1, 0)], {0xd3: 7})
    assert info.ask()[3] == {'dsp_meter.total': 1, 'tuner.activation': 0}


def test_no_settings_and_no_nam(m4emu):
    assert Info(m4emu, [], 0, [], {}).ask() == {0: 1, 1: [], 2: 0, 3: {}, 4: {}}


def test_build_lists_the_features_on_and_their_settings(monkeypatch):
    stock = os.environ.get('HX_STOMP_HXF')
    if not stock:
        pytest.skip('HX_STOMP_HXF is not set')
    archive = pa.load_l6ia_from_any(stock)[0]
    load = lambda index: pa.get_entry_swapped(archive, index)
    seen = {}
    real = bi.info_inc
    monkeypatch.setattr(bi, 'info_inc', lambda *a: seen.setdefault('args', a) and real(*a))
    monkeypatch.setenv('HX_NAM_SLOTS', '0')
    flags = {'HX_BUILD_INFO': '1', 'HX_DSP_METER': '1', 'HX_BPM': '1'}
    pm.menu_entry0(load(0), features.load(), flags, None, others=load)
    names, nam, settings = seen['args']
    assert names == ['bpm', 'build_info', 'dsp_meter', 'splash'] and nam == 0, 'splash has no flag: always built'
    assert [s[0] for s in settings if s[0].startswith('dsp_meter.')] == ['dsp_meter.browser', 'dsp_meter.blocks', 'dsp_meter.total']


def test_params_set_this_builds_settings_then_read(m4emu):
    info = Info(m4emu, ['setlists', 'tuner'], 0, SETTINGS, {0xf9: 0, 0xe0: 0})
    got = info.ask(params=msgpack.packb({0xf9: 1, 0xe0: 1}))
    assert info.set == [(0xf9, 1), (0xe0, 1)]
    assert got[3]['setlists.enabled'] == 1 and got[3]['tuner.activation'] == 1, 'the reply reads the new values'


@pytest.mark.parametrize('params', [
    {0x20: 1},                      # a stock setting's ID: never set from here
    {0xd3: 3},                      # above dsp_meter.total's max, 2
    [1, 2],                         # not a map
    {0xf9: 'On'},                   # not an unsigned int
])
def test_anything_else_gets_the_error_reply_and_sets_nothing(m4emu, params):
    info = Info(m4emu, ['setlists'], 0, SETTINGS, {0xf9: 0})
    assert info.call(msgpack.packb(params), 0x77) == 0xfffffffd
    assert info.set == [] and info.replies == []
