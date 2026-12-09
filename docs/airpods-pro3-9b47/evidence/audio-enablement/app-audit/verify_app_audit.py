#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify source hashes/excerpts and bounded UARP send inventory.

Standard library only. Does not execute Kotlin/native app code, firmware, root
helpers, networking, or Bluetooth. This is a source audit, not a runtime test.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
COMMIT='bc556f1111cf98b838dd7d57e4605353ce15517e'


def require(ok,message):
    if not ok:
        raise ValueError(message)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',required=True,type=Path)
    parser.add_argument('--out',type=Path,help='optional receipt directory outside this evidence package')
    args=parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence directory')
    spec=json.loads((HERE/'source-spec.json').read_text())
    require(spec['repository_commit']==COMMIT,'repository commit label')
    content={};excerpts=0
    for row in spec['source_files']:
        raw=(args.repo/row['path']).read_bytes()
        require(len(raw)==row['bytes'],row['path']+' byte count')
        require(hashlib.sha256(raw).hexdigest()==row['sha256'],row['path']+' SHA-256')
        text=raw.decode();content[row['path']]=text;lines=text.splitlines(keepends=True)
        for excerpt in row['excerpts']:
            value=''.join(lines[excerpt['first_line']-1:excerpt['last_line']])
            require(value==excerpt['text'],row['path']+' excerpt text')
            require(hashlib.sha256(value.encode()).hexdigest()==excerpt['sha256'],row['path']+' excerpt SHA-256')
            excerpts+=1

    types={};calls=0
    for inventory in spec['send_inventories']:
        text=content[inventory['path']];found=[]
        for match in re.finditer(inventory['pattern'],text):
            token=match.group(1).strip()
            require(re.fullmatch(r'0x[0-9a-fA-F]+|[0-9]+',token) is not None,'nonliteral send type needs review')
            found.append({'line':text.count('\n',0,match.start())+1,'message_type':int(token,0),'literal':token})
        require(found==inventory['calls'],inventory['path']+' direct send call inventory')
        sent=sorted({x['message_type'] for x in found})
        require(sent==inventory['types'],inventory['path']+' message type inventory')
        require(0x11 not in sent,inventory['path']+' contains a type-0x11 sender')
        types[inventory['path'].rsplit('/',1)[1]]=[hex(t) for t in sent]
        calls+=len(found)

    by_name={path.rsplit('/',1)[1]:value for path,value in content.items()}
    anchors={
        'FirmwareUpdateSession.kt':[
            '5 -> incomingAsset(peer, data)',
            'if (!peer.transferProtocol || (peer.id == 0 && onBatteryHealth == null)) return',
            'if (root.model !in firmwareBudModels || !root.transferProtocol) return',
            'send(peer, 0x0d, mtic.announcement)',
            'send(peer, 6, ByteBuffer.allocate(8).putShort(mtic.id.toShort()).putInt(mtic.offset)',
            'send(peer, 9, words(mtic.id, mtic.result))',
            'if (matchingModel) onBatteryHealth?.invoke(reading)',
        ],
        'CaseMtic.kt':[
            'private val structure = ByteArray(44)',
            'if (section == Section.PAYLOAD) healthLayout?.collect(data, offset - start, healthFields)',
            'offset += count',
            'metadataLength == MticBatteryHealth.METADATA_SIZE',
            'if (part == parts) result = 1 else descriptor()',
        ],
        'MticBatteryHealth.kt':[
            'CASE("A3122", 962,',
            'BUD("A3064", 1015,',
            'BUD_CAPACITY("A3064", 213,',
            'const val METADATA_SIZE = 25',
        ],
        'AACPManager.kt':[
            'it.sent && it.received && ownsAudioSocket(it.socket) && device.state.value.controlSession == it.session',
            'else if (updateController.isInitialized()) updateController.value.feed(sourceSocket, packet)',
            '/** Captured-transport writes never enter packet history or raw logs. */',
        ],
        'FirmwareUpdateController.kt':[
            'if (!prepareTransfer(run, run.install.await(), session)) return@coroutineScope',
            'scheduleReadRetry = { retry -> scope.launch { delay(5_000); retry() } },',
        ],
        'AppleRepository.kt':['batteryHealth = state.batteryHealth,'],
        'LibrePodsService.kt':['if (state.batteryHealth != previousState.batteryHealth) {'],
    }
    for name,strings in anchors.items():
        for value in strings:
            require(value in by_name[name],name+' semantic source anchor')
    result={
        'all_passed':True,
        'repository_source_commit_label':COMMIT,
        'source_files_verified':len(spec['source_files']),
        'source_excerpts_verified':excerpts,
        'literal_send_calls_verified':calls,
        'send_types':types,
        'semantic_source_anchors_verified':sum(len(x) for x in anchors.values()),
        'built_in_type_0x11_sender_present_in_audited_classes':False,
        'generic_raw_packet_facility_excluded_from_negative':True,
        'runtime_mtic_asset_or_payload_observed':False,
        'app_or_firmware_executed':False,
        'device_requests_sent':0,
    }
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
        (args.out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
