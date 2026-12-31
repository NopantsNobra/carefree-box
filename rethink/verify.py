"""Cross-check browser module's real JSONL against the production Python host."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from host_agent.agent import HostReceiver
from host_agent.orchestrator import HostOrchestrator
from host_agent.transport.virtual import VirtualTransport
from host_agent.capabilities.windows import WindowsExecutor
from host_agent.capabilities.displayconfig import Topology
from host_agent.protocol import envelope


class Desktop:
    def __init__(self, scenario):
        self.external = scenario != 'no-display'
        self.endpoint = 1
        self.muted = scenario == 'muted'
        self.mode = 'internal'
        self.writes = 0

    def audio_endpoint(self):
        return str(self.endpoint), self

    def GetMute(self):
        return int(self.muted)

    def SetMute(self, value, _context):
        self.writes += 1
        self.muted = bool(value)

    def display_power(self, _power):
        self.writes += 1
        return True

    def topology(self):
        return Topology(2 if self.external else 1, 1 if self.mode == 'internal' else 2,
                        2 if self.mode == 'extend' else 1, self.mode)

    def projection(self, mode):
        self.writes += 1
        self.mode = mode
        return 0


def run():
    study = json.loads(subprocess.check_output(['node', str(ROOT/'rethink/test_model.js')]))
    transactions = 0
    outcomes = {}
    for case in study.pop('stream'):
        pc = Desktop(case['scenario'])
        wire = VirtualTransport()
        receiver = HostReceiver(wire, expected_device='dbx-study')
        host = HostOrchestrator(wire, receiver=receiver, executor=WindowsExecutor(pc))
        wire.connect()

        def send(msg):
            # JSON from the JS device, including arbitrary byte boundaries.
            frame = (json.dumps(msg, separators=(',', ':'))+'\n').encode()
            for off in range(0, len(frame), 13):
                wire.device_send(frame[off:off+13])
                host.pump()
            return receiver.inbound[-1].outcome

        assert send(case['boot']) == 'accept' and pc.writes == 0
        for item in case['frames']:
            if item['action'] == 'restore':
                if case['scenario'] == 'changed-output':
                    pc.endpoint += 1
                    pc.muted = False
                if case['scenario'] == 'external-unmute':
                    pc.muted = False
            request = item['submit']
            assert send(request) == 'accept'
            reply = envelope.decode_line(wire.device_read())
            assert reply.ok, reply.reason
            m = reply.message
            assert m['kind'] == 'host.result.deliver' and m['result_source'] in ('unknown','software_simulation')
            assert m['request_id'] == item['applied']['request_id'] and m['boot_id'] == request['boot_id']
            assert m['payload']['status'] == item['status'], (m,item)
            assert (pc.muted,pc.mode) == (item['muted'],item['projection'])
            assert send(item['applied']) == 'accept' and host.lifecycle.get(request['request_id']).applied
            saved = pc.writes
            assert send(request) == 'duplicate_ignored' and saved == pc.writes and not wire.device_read()
            outcomes[item['status']] = outcomes.get(item['status'],0)+1
            transactions += 1
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'state.json'
            host.save_state(f)
            fresh=HostOrchestrator(VirtualTransport())
            fresh.load_state(f)
            assert fresh.lifecycle.get(request['request_id']).applied
        wire.disconnect()
        wire.connect()
        assert send(item['applied']) == 'reject' and receiver.inbound[-1].reason=='boot_required'
    return dict(evidence='software_simulation',scope='Node browser model vs Python WindowsExecutor with fake OS; no hardware or target Windows',
                **study,host_roundtrips=transactions,statuses=outcomes,duplicates_suppressed=transactions,
                host_scenarios=['normal','muted','no-display','changed-output','external-unmute'])

if __name__ == '__main__':
    result=json.dumps(run(),indent=2)+'\n'
    if len(sys.argv)>1:
        Path(sys.argv[1]).write_text(result, encoding='utf-8')
    print(result,end='')
