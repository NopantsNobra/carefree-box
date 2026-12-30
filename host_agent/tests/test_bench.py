"""Regression tests for physical-port entry and capability adapter contracts.
Backend doubles prove logic only, never Windows or hardware acceptance."""
import unittest
from unittest.mock import patch
from host_agent.agent import HostReceiver
from host_agent.capabilities.windows import WindowsExecutor
from host_agent.capabilities.base import CapabilityResult
from host_agent.orchestrator import HostOrchestrator
from host_agent.protocol import envelope
from host_agent.transport.serial import SerialTransport
from host_agent.transport.virtual import VirtualTransport
from host_agent.tests.helpers import make_message

class CountExecutor:
    def __init__(self):self.calls=0
    def execute(self, capability, action, payload):
        self.calls+=1
        return CapabilityResult("success",action,{},"software_simulation")

class StrictReceiver(unittest.TestCase):
    def setUp(self):
        self.t=VirtualTransport(); self.t.connect()
        self.e=CountExecutor()
        self.o=HostOrchestrator(self.t,receiver=HostReceiver(self.t,expected_device="deskbox-test-01"),executor=self.e)
    def send(self,**kw):
        self.t.device_send(envelope.encode(make_message(**kw)));self.o.pump()
    def boot(self,boot="boot-0001",event="boot-event"):
        self.send(kind="device.boot",boot_id=boot,event_id=event,request_id=event,capability="device_power",payload={})
    def test_no_action_before_boot_wrong_device_wrong_direction_legacy(self):
        self.send(event_id="x");self.assertEqual(self.e.calls,0)
        self.boot()
        self.send(event_id="wrong",device_id="unknown")
        self.send(event_id="legacy",project_id="desk-box-pro-v21")
        self.send(event_id="forged",kind="host.task.completed",payload={})
        self.assertEqual(self.e.calls,0)
        self.send(event_id="valid");self.assertEqual(self.e.calls,1)
    def test_new_event_same_request_cannot_reexecute(self):
        self.boot();self.send(event_id="submit");self.assertEqual(self.e.calls,1)
        self.send(kind="device.result.applied",revision=5,event_id="apply",payload={})
        self.send(event_id="repeat",revision=6)
        self.assertEqual(self.e.calls,1)
        self.assertEqual(self.o.lifecycle.get("req-0001").status,"applied")
    def test_late_ack_rejected_reconnect_requires_boot(self):
        self.boot();self.send(event_id="submit")
        self.o._delivery_deadline=0
        self.send(kind="device.result.applied",revision=5,event_id="late",payload={})
        self.assertEqual(self.o.lifecycle.get("req-0001").status,"completed_delivery_unknown")
        self.t.disconnect();self.t.connect()
        self.send(event_id="reconnect",request_id="r2")
        self.assertEqual(self.e.calls,1)
    def test_new_boot_retires_previous(self):
        self.boot();self.send(event_id="submit")
        self.boot("boot-0002","boot-two")
        self.send(event_id="stale",request_id="r2")
        self.assertEqual(self.e.calls,1)
        self.assertFalse(self.o.busy)
    def test_action_list_is_rejected_not_crash(self):
        self.boot();self.send(event_id="bad",payload={"action":["set_mute"]})
        self.assertEqual(self.e.calls,0)
    def test_per_request_revision(self):
        self.boot();self.send(event_id="submit")
        self.send(kind="device.result.applied",revision=5,event_id="apply",payload={})
        self.send(event_id="submit2",request_id="r2")
        msg=envelope.decode_line(self.t.device_read().splitlines()[-1]).message
        self.assertEqual(msg["revision"],4)
        self.assertEqual(self.e.calls,2)
    def test_no_stage_skip(self):
        self.boot();self.send(kind="device.result.applied",revision=5,event_id="skip",payload={})
        self.assertEqual(self.e.calls,0)
        self.assertIsNone(self.o.lifecycle.get("req-0001"))

class FakeVolume:
    muted=False
    def GetMute(self):return self.muted
    def SetMute(self,value,_):self.muted=bool(value)
class Backend:
    def __init__(self):
        self.id="endpoint-1";self.v=FakeVolume();self.proj=[];self.display=[]
    def audio_endpoint(self):return self.id,self.v
    def display_power(self,p):self.display.append(p);return True
    def projection(self,p):self.proj.append(p);return 0

class WindowsContracts(unittest.TestCase):
    def setUp(self):self.b=Backend();self.e=WindowsExecutor(self.b)
    def mute(self):return self.e.execute("windows_audio","set_mute",{"muted":True,"save_previous":True})
    def test_save_once_restore_original_muted_or_unmuted(self):
        self.assertEqual(self.mute().status,"success");self.mute()
        self.assertFalse(self.e.saved[1])
        self.e.execute("windows_audio","restore_audio",{})
        self.assertFalse(self.b.v.muted)
        self.b.v.muted=True;self.mute();self.e.execute("windows_audio","restore_audio",{})
        self.assertTrue(self.b.v.muted)
    def test_endpoint_change_no_override(self):
        self.mute();self.b.id="endpoint-2";self.b.v.muted=False
        self.assertEqual(self.e.execute("windows_audio","restore_audio",{}).status,"failure")
        self.assertFalse(self.b.v.muted)
    def test_external_unmute_not_overwritten(self):
        self.b.v.muted=True;self.mute();self.b.v.muted=False
        self.e.execute("windows_audio","restore_audio",{})
        self.assertFalse(self.b.v.muted)
    def test_screen_and_projection_partial_never_claim_physical_success(self):
        r=self.e.execute("windows_display","set_display_power",{"power":"off","mute":True,"save_previous":True})
        self.assertEqual((r.status,r.observed["physical_screen_state"],r.result_source),("partial","unknown","software_simulation"))
        self.assertEqual(self.e.execute("windows_projection","set_projection",{"mode":"extend"}).status,"partial")
        self.assertEqual(self.e.execute("windows_projection","set_projection",{"mode":"/extend & reboot"}).status,"failure")
        self.assertEqual(self.b.proj,["extend"])
    def test_restart_never_runs(self):
        self.assertEqual(self.e.execute("windows_restart","request_restart",{}).status,"unsupported_capability")

class FakeSerial:
    is_open=True
    in_waiting=4
    def __init__(self,**kwargs):self.kwargs=kwargs
    def read(self,n):return b"test"[:n]
    def write(self,b):return len(b)-1
    def close(self):self.is_open=False

class SerialContracts(unittest.TestCase):
    def test_partial_write_disconnects(self):
        t=SerialTransport("COM7",factory=FakeSerial); t.connect()
        self.assertEqual(t.read(),b"test")
        from host_agent.transport.base import TransportError
        with self.assertRaises(TransportError):t.write(b"hi")
        self.assertFalse(t.connected)

class DisplayTopologyTests(unittest.TestCase):
    def test_abi_sizes_and_mode_evidence(self):
        import ctypes
        from host_agent.capabilities.displayconfig import PathInfo, ModeInfo, Topology
        self.assertEqual(ctypes.sizeof(PathInfo),72)
        self.assertEqual(ctypes.sizeof(ModeInfo),64)
        self.assertTrue(Topology(2,2,1,"clone").confirms("clone"))
        self.assertTrue(Topology(2,2,2,"extend").confirms("extend"))
        self.assertFalse(Topology(1,1,1,"extend").confirms("extend"))
        self.assertFalse(Topology(2,2,1,"extend").confirms("extend"))
    def test_no_external_no_side_effect_and_readback_success(self):
        from host_agent.capabilities.displayconfig import Topology
        b=Backend();b.topology=lambda:Topology(1,1,1,"internal")
        e=WindowsExecutor(b)
        r=e.execute("windows_projection","set_projection",{"mode":"clone"})
        self.assertEqual(r.observed["reason"],"no_external_display")
        self.assertFalse(b.proj)
        b.topology=lambda:Topology(2,2,2,"extend")
        r=e.execute("windows_projection","set_projection",{"mode":"extend"})
        self.assertEqual(r.status,"success")
        self.assertEqual(r.result_source,"software_simulation")

class RestartPreviewTests(unittest.TestCase):
    def test_countdown_and_cancellation(self):
        from host_agent.capabilities.restart_preview import Countdown
        countdown=Countdown(10)
        self.assertEqual(countdown.outcome(14.999),"waiting")
        self.assertEqual(countdown.outcome(15),"dry_run_completed")
        countdown.cancel()
        self.assertEqual(countdown.outcome(15),"cancelled")
    def test_opt_in_preview_does_not_claim_restart(self):
        ex=WindowsExecutor(Backend(),restart_preview=lambda:"dry_run_completed")
        r=ex.execute("windows_restart","request_restart",{"mode":"confirmed_countdown"})
        self.assertEqual(r.status,"partial")
        self.assertFalse(r.observed["restart_executed"])
        self.assertEqual(r.result_source,"software_simulation")
