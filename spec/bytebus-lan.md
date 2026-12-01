# ByteBus LAN v1 adapter

Wire contract: [Leviathan ByteBus LAN v1](https://github.com/JosiahAlanLee/Leviathan/blob/9ddda8a4d8406ce83049fb0d13c724fd43925cf6/docs/BYTEBUS_LAN.md). This is a control-rate state bridge, not a replacement for the clocked physical cable or HydraPy Studio transport. No score format changes.

Set environment variables before launching Rack (example addresses, substitute your own):

```sh
export BYTEBUS_LAN_BIND=192.168.1.20:9489
export BYTEBUS_LAN_PEER=192.168.1.10:9488
export BYTEBUS_LAN_TX_STREAM=2
export BYTEBUS_LAN_RX_STREAM=1
```

Open the Gorgon context menu, ByteBus LAN v1 > Enable. Turn on Remote BUS IN separately to apply held remote words to V3's existing mute/FILL layer. A patched physical BUS IN always takes priority. Remote state is absent on timeout (750 ms), not zero; existing BusInput disconnect handling clears its overlay. No new local clock pulses are created. BUS OUT is published locally at 25 Hz with an exact cumulative count of local publication strobes. Stops publish absent; never directly echo a received packet. Closing or disabling the module closes the socket and sends a best-effort absent frame. Socket operations occur on a dedicated worker; only lock-free atomic mailboxes cross the Rack audio thread. Status and settings are intentionally session-only.

Use the relay in Leviathan to fan out explicit source/stream routes; no port forwarding, WAN or untrusted networks. No authentication. One subscription per module; each module needs a distinct local UDP port. No claim of cross-machine sample-accurate timing. Verify on real hardware before performance.
