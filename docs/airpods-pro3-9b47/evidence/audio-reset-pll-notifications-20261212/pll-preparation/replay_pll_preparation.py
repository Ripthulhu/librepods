#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary 9B47 periodic correction with original initialized PLL preparation.

Executes original initialization, getter, translation and DMA pair encoding
against explicit software register inputs. Inherits the pinned periodic replay.
No device/network I/O, DMA execution, measured frequency or audible effect.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys

import unicorn
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
SIZE = 2546848
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
PERIODIC_PATH = 'audio-service-periodic-20261212/periodic-update/replay_periodic_update.py'
PERIODIC_SHA = '2bf327988f2fbe5ed5bc9d90291fda41fca73da0bf852bc12e3c30d5484fcbcc'
PLL, PLL_PORT, PLL_LOCK = 0x2001126c, 0x20188000, 0x20188100
INITIAL_REGISTERS = {0x14: 0x00000840, 0x1c: 0x00140000, 0x20: 0xa1d49518}
PLL_SKIPS = {0x161d3e: 0x161d5c, 0x161d8e: 0x161db8}


def require(value, label):
    if not value:
        raise AssertionError(label)


def float_value(bits):
    return struct.unpack('<f', struct.pack('<I', bits))[0]


def signed(bits):
    return struct.unpack('<i', struct.pack('<I', bits))[0]


def load_periodic(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/PERIODIC_PATH).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    path = evidence_root/PERIODIC_PATH
    require(hashlib.sha256(path.read_bytes()).hexdigest() == PERIODIC_SHA, 'Periodic baseline identity')
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('pll_preparation_periodic', path)
    periodic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(periodic)
    return periodic, periodic.load_ordering(evidence_root)


def replay_type(periodic, ordering, restart, queue, base):
    Parent = periodic.replay_type(ordering, restart, queue, base)

    class Replay(Parent):
        def __init__(self, firmware):
            self.pll_enabled = False
            self.pll_registers = dict(INITIAL_REGISTERS)
            self.pll_observed = []
            self.pll_returns = []
            self.pll_coverage = {}
            self.original_pll_addresses = set()
            super().__init__(firmware)

        def hook(self, u, at, size, data):
            self.pll_coverage[at] = size
            if self.pll_returns and at == self.pll_returns[-1]['return_to']:
                row = self.pll_returns.pop()
                row['status'] = hex(u.reg_read(UC_ARM_REG_R0))
                if row['operation'] == 'original_pll_prepare':
                    row['prepared_address'] = hex(self.r32(row.pop('address_output')))
                    row['prepared_word'] = hex(self.r32(row.pop('word_output')))
                    row['changed_flag'] = self.r8(PLL+0x38)
                else:
                    row['computed_frequency'] = float_value(self.r32(row.pop('frequency_output')))
                self.pll_observed.append(row)
                self.calls.append(dict(row))
            if self.pll_enabled:
                if at in (0x162430, 0x1622e4):
                    require(u.reg_read(UC_ARM_REG_R0) == PLL, 'Original tracker uses initialized PLL')
                    row = {'operation': 'original_pll_get' if at == 0x162430 else 'original_pll_prepare',
                           'entry': hex(at), 'return_to': u.reg_read(UC_ARM_REG_LR) & ~1}
                    if at == 0x162430:
                        row['frequency_output'] = u.reg_read(UC_ARM_REG_R1)
                    else:
                        row.update({'address_output': u.reg_read(UC_ARM_REG_R1),
                                    'word_output': u.reg_read(UC_ARM_REG_R2),
                                    'requested_offset': float_value(u.reg_read(UC_ARM_REG_S0))})
                    self.pll_returns.append(row)
                    self.original_pll_addresses.add(at)
                    # Execute this entry instead of the parent's opaque reply.
                    return
                if at == 0x1cd786 and u.reg_read(UC_ARM_REG_R0) == PLL_PORT:
                    # Execute the original register-read adapter; control only
                    # its final register interface below.
                    self.original_pll_addresses.add(at)
                    return
                if at == 0x166196:
                    require(u.reg_read(UC_ARM_REG_R0) == PLL_PORT, 'Controlled PLL register object')
                    offset = u.reg_read(UC_ARM_REG_R2)
                    require(offset in self.pll_registers, 'Declared PLL register offset')
                    output = self.r32(u.reg_read(UC_ARM_REG_SP))
                    value = self.pll_registers[offset]
                    self.w32(output, value)
                    self.calls.append({'operation': 'controlled_pll_register_read',
                                       'offset': hex(offset), 'value': hex(value)})
                    self.ret(0)
                    return
                if at == 0x1661e8:
                    raise AssertionError('This package must never program the PLL register')
                if at == 0x168300:
                    self.calls.append({'operation': 'controlled_pll_lock'})
                    self.ret(0)
                    return
                if at in PLL_SKIPS:
                    self.log_skips.append({'from': hex(at), 'resume': hex(PLL_SKIPS[at])})
                    u.reg_write(UC_ARM_REG_PC, PLL_SKIPS[at] | 1)
                    return
                if at == 0x1664d8:
                    self.calls.append({'operation': 'original_dma_fraction_encoder',
                                       'fraction': float_value(u.reg_read(UC_ARM_REG_S0))})
                if at == 0x13202e:
                    self.calls.append({'operation': 'original_tracker_pll_adapter',
                                       'integer_argument': signed(u.reg_read(UC_ARM_REG_R1))})
            super().hook(u, at, size, data)

        def initialize_pll(self):
            # The fixed object/header/reference inputs follow the source layout;
            # full boot construction is not replayed. Divider decoding and all
            # initialized scale/baseline stores run as original instructions.
            self.u.mem_write(PLL, bytes(0x40))
            self.w32(PLL, 0x242158)
            self.w32(PLL+0x1c, PLL_LOCK)
            self.w32(PLL+0x20, 40000000)
            self.w32(PLL+0x3c, PLL_PORT)
            self.w32(base.TRACKER+0x21c, PLL)
            self.u.reg_write(UC_ARM_REG_R8, 0x20034398)
            self.pll_enabled = True
            row = self.invoke(0x161c88, PLL)
            require(row['return'] == '0x0', 'Original PLL initializer succeeds')
            values = self.pll_snapshot()
            require(values['nominal_frequency'] == 12288000.0, 'Declared registers initialize nominal readback')
            require(values['saved_dividers'] == [2, 16, 10], 'Original concrete getters decode declared fields')
            require(values['changed_flag'] == 0, 'Initialization starts unchanged')
            return row

        def pll_snapshot(self):
            return {'object': hex(PLL), 'reference_scalar': self.r32(PLL+0x20),
                    'scale': float_value(self.r32(PLL+0x24)),
                    'nominal_frequency': float_value(self.r32(PLL+0x28)),
                    'baseline_divider': float_value(self.r32(PLL+0x2c)),
                    'saved_dividers': list(self.u.mem_read(PLL+0x30, 3)),
                    'saved_fraction': float_value(self.r32(PLL+0x34)),
                    'changed_flag': self.r8(PLL+0x38),
                    'controlled_registers': {hex(k): hex(v) for k,v in self.pll_registers.items()}}

        def snapshot(self):
            row = super().snapshot()
            row.pop('controlled_pll_frequency', None)
            if self.pll_enabled:
                row['pll'] = self.pll_snapshot()
            return row

    return Replay


def suite(periodic, ordering, restart, queue, base, firmware):
    Replay = replay_type(periodic, ordering, restart, queue, base)
    fixtures = [('native_one_from_raw_zero', 0, 0, 1, 0xa1d49530),
                ('positive_correction', 12288, 48, 48, 0xa1d497a0),
                ('negative_correction', -12288, -48, -48, 0xa1d492a0),
                ('positive_step_cap', 122880, 486, 122, 0xa1d49b80),
                ('negative_step_cap', -122880, -486, -122, 0xa1d48ec0)]
    cases, coverage, original = [], {}, set()
    for name, residual, raw_expected, step_expected, word_expected in fixtures:
        r = Replay(firmware)
        setup = r.prepare_retained()
        drained = r.scan()
        initialized = r.initialize_pll()
        r.setup_periodic(residual)
        before = r.snapshot()
        r.invoke(0x159340, r.second_event)
        scan = r.scan()
        request = 1 if raw_expected == 0 else raw_expected
        require(scan['return'] == '0x0', name+' scanner returns')
        outputs = [v for v in r.observed if v['entry'] == '0x141b4a']
        residuals = [v for v in r.observed if v['entry'] == '0x12d128']
        require(len(outputs) == len(residuals) == 1 and outputs[0]['raw_correction'] == raw_expected and
                residuals[0]['residual'] == residual, name+' actual periodic calculation and raw correction')
        require(scan['after']['request_words'] == [215000, 0, request & 0xffffffff, step_expected & 0xffffffff],
                name+' scheduled request and original cap')
        require(scan['after']['tracker_state'] == 'updt' and scan['after']['lrs_state'] == 2,
                name+' real software scheduler arms request')
        require(all(v['pending'] == 0 for v in scan['after']['sources']) and
                len(queue.ops(scan, 'original_submit_trigger')) == 1 and
                len(queue.ops(scan, 'irq_enable')) == 1 and
                not queue.ops(scan, 'original_update_complete'), name+' one arm, consumed sources and no completion')
        gets = queue.ops(scan, 'original_pll_get')
        prep = queue.ops(scan, 'original_pll_prepare')
        adapters = queue.ops(scan, 'original_tracker_pll_adapter')
        fractions = queue.ops(scan, 'original_dma_fraction_encoder')
        require(len(gets) == len(prep) == len(adapters) == len(fractions) == 1,
                name+' original getter, adapter, preparation and encoder each run once')
        require(gets[0]['computed_frequency'] == 12288000.0 and gets[0]['status'] == '0x0',
                name+' original readback equals seeded nominal')
        require(adapters[0]['integer_argument'] == step_expected and prep[0]['requested_offset'] == step_expected,
                name+' exact integer to float adapter')
        require(prep[0]['status'] == '0x0' and prep[0]['prepared_address'] == '0x4246e020',
                name+' original preparation produces selected address')
        word = int(prep[0]['prepared_word'], 16)
        require(word == word_expected, name+' fixed native encoding vector')
        require((word & 0xfe000000) == 0xa0000000, name+' unrelated upper bits preserved')
        stored = bytes.fromhex(scan['after']['lrs_stored_trigger'])
        require(struct.unpack_from('<II', stored, 0x24) == (word, 0x4246e020),
                name+' actual submission stores exact prepared address and word')
        writes = [v for v in scan['calls'] if v['operation'] == 'register_write']
        require(any(v['offset'] == '0x28' and v['value'] == 0x4246e020 for v in writes) and
                any(v['offset'] == '0x2c' and v['value'] == word for v in writes),
                name+' exact pair reaches controlled trigger-register interfaces')
        require(r.pll_registers == INITIAL_REGISTERS and r.r8(PLL+0x38) == 1,
                name+' preparation sets flag without changing the source register')
        require(not queue.ops(scan, 'controlled_pll_get') and not queue.ops(scan, 'controlled_pll_prepare'),
                name+' no opaque PLL reply in periodic scan')
        cases.append({'case': name, 'inputs': {'residual': residual, 'initial_registers':
                      {hex(k):hex(v) for k,v in INITIAL_REGISTERS.items()}},
                      'expected_raw': raw_expected, 'expected_step': step_expected,
                      'setup': {'after_restart': setup['lifecycle']['restart']['start']['after'],
                                'old_completion_errors': [v['error'] for v in queue.ops(drained,'error_report')]},
                      'pll_initialization': initialized, 'before_signal': before,
                      'scan': scan, 'calculation_observations': r.observed,
                      'prepared_fraction': fractions[0]['fraction'], 'prepared_word': hex(word)})
        coverage.update(r.pll_coverage)
        original.update(r.original_pll_addresses)
    controlled = ((ordering.CONTROLLED_ENTRIES-{0x1419fc,0x162430,0x1622e4}) |
                  periodic.NEW_CONTROLLED | set(PLL_SKIPS) | {0x168300,0x166196})
    reached = sorted(at for at in coverage if at < len(firmware) and (at not in controlled or at in original))
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
              'fixture_count': len(cases), 'unicorn_version': unicorn.__version__,
              'dependencies': [{'path': PERIODIC_PATH, 'sha256': PERIODIC_SHA},
                               {'path': periodic.ORDERING_PATH, 'sha256': periodic.ORDERING_SHA},
                               {'path': ordering.RESTART_PATH, 'sha256': ordering.RESTART_SHA}]+
                              [{'path':p,'sha256':h} for p,h in restart.DEPENDENCIES.values()],
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'controlled_entries': [hex(v) for v in sorted(controlled)],
              'partially_controlled_entries': ['0x1cd786'],
              'cases': cases,
              'limits': [
                  'Finite initialized software fixture: R=2, Q=16, N=10 and fraction word0xa1d49518 are explicit inputs, not measured AirPods divider settings.',
                  'Original initialization/getters/translation/encoder, integer-to-float adapter, PI/cap and scheduler flow execute; full boot and external provider construction do not.',
                  'PLL read interface0x166196 returns declared register words. Original read adapter0x1cd786 executes only for the supplied PLL interface; inherited LRS reads remain controlled at that adapter.',
                  'Two inherited PLL initialization diagnostic regions and inherited periodic diagnostics are bypassed; listed lock/hardware/IRQ/timing/notification interfaces remain controlled.',
                  'Setup uses the prior controlled ordinary baseline adjustment. Original PLL execution is enabled after restart/draining old completion; no fresh completion is delivered after the new arm.',
                  'Preparation marks changed before any modeled register update, returns a pair, and does not change the controlled source register. No DMA execution, physical clock correction, feedback convergence or audio result is claimed.',
              ]}
    return result, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned source image')
    periodic, dependencies = load_periodic(args.evidence_root)
    result, _ = suite(periodic, *dependencies, firmware)
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(json.dumps({k:result[k] for k in ('result','fixture_count','executed_firmware_address_count')},indent=2))


if __name__ == '__main__':
    main()
