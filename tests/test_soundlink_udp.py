import socket
import struct
import unittest
from pathlib import Path
from gorgon.soundlink_udp import Receiver, Loopback, decode, LEASE_NS

FIXTURE = Path(__file__).resolve().parents[1] / "spec/fixtures/soundlink-udp-v1.txt"
PEER = ("127.0.0.1", 10001)
OTHER = ("127.0.0.1", 10002)

def frame(seq, gate=0, playing=True, velocity=8.0, pitch=0.25):
    b = bytearray(struct.pack("<8sIIQQB7sd", b"GORGLNK2", 1, 336, seq, 0, playing, bytes(7), 1.0))
    for i in range(6):
        b.extend(struct.pack("<hH8f3f", -1, 0, *([0.0]*8), gate if i == 0 else 0, velocity if i == 0 else 0, pitch if i == 0 else 0))
    return bytes(b)

class SoundLinkUdpTest(unittest.TestCase):
    def test_golden_wire(self):
        for line in FIXTURE.read_text().splitlines():
            if not line or line.startswith("#"):
                continue
            name, verdict, wire = line.split()
            with self.subTest(name=name):
                data = b"" if wire == "-" else bytes.fromhex(wire)
                if verdict == "accept":
                    self.assertEqual(len(decode(data).lanes), 6)
                else:
                    with self.assertRaises(ValueError):
                        decode(data)

    def test_baseline_stop_expiry_and_no_implicit_retrigger(self):
        r = Receiver()
        self.assertEqual(r.receive(frame(1,10), PEER, 0), [])
        self.assertEqual(r.receive(frame(2,0), PEER, 1), [])
        on = r.receive(frame(3,10), PEER, 2)
        self.assertEqual([(e.kind,e.lane,e.value.pitch) for e in on], [("on",0,0.25)])
        self.assertEqual(r.receive(frame(4,10,pitch=1), PEER, 3), [])
        self.assertEqual(r.receive(frame(5,0), OTHER, 4), [])
        self.assertEqual(r.receive(frame(4,0), PEER, 5), [])
        self.assertEqual(r.receive(b"bad", PEER, 6), [])
        self.assertEqual(r.last_ns, 3)
        self.assertEqual([(e.kind,e.lane) for e in r.expire(3+LEASE_NS)], [("off",0)])
        self.assertEqual(r.receive(frame(1,10), OTHER, 3+LEASE_NS+1), [])
        self.assertEqual(r.receive(frame(2,0), OTHER, 3+LEASE_NS+2), [])
        self.assertEqual(len(r.receive(frame(3,10), OTHER, 3+LEASE_NS+3)),1)
        self.assertEqual([e.kind for e in r.receive(frame(4,10,False), OTHER, 3+LEASE_NS+4)], ["off"])
        self.assertEqual(r.receive(frame(5,10), OTHER, 3+LEASE_NS+5), [])

    def test_sequence_wrap_and_zero_velocity(self):
        r = Receiver()
        r.receive(frame((1<<64)-1), PEER, 0)
        self.assertEqual(r.receive(frame(0,10,velocity=0),PEER,1), [])
        self.assertEqual(r.receive(frame(1,10),PEER,2), [])
        self.assertEqual(r.receive(frame((1<<63)+1,0),PEER,3), [])
        self.assertEqual(r.sequence,1)
        r.receive(frame(2),PEER,4)
        self.assertEqual(len(r.receive(frame(3,10),PEER,5)),1)

    def test_real_loopback(self):
        rx = Loopback(0)
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as tx:
                tx.bind(("127.0.0.1",0))
                addr=rx.socket.getsockname()
                tx.sendto(frame(1),addr)
                tx.sendto(frame(2,10),addr)
                tx.sendto(frame(3),addr)
                tx.sendto(frame(4)+b"x",addr)
                import time
                deadline=time.monotonic()+1
                edges=[]
                while rx.state.accepted<3 or rx.state.rejected<1:
                    edges.extend(rx.poll())
                    if time.monotonic()>deadline:
                        self.fail("loopback deadline")
                    time.sleep(0.001)
                self.assertEqual([e.kind for e in edges],["on","off"])
        finally:
            rx.close()

if __name__ == "__main__":
    unittest.main()
