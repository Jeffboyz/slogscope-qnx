#!/usr/bin/env python3
"""Deterministically generate the original sample logs shipped with SlogScope.

These are synthetic, hand-designed scenarios in slog2info style — not copied
from any real device. Run: python3 samples/generate_samples.py
"""
from pathlib import Path

HERE = Path(__file__).parent


def line(sec, pid, tid, sev, buf, msg, minute=0, ms=0):
    return (f"Dec 12 08:{minute:02d}:{sec:02d}.{ms:03d}  {pid:>6}  {tid:>3}  "
            f"{sev:<8}  {buf:<14}  {msg}")


def healthy():
    rows = [
        line(1, 1, 1, "INFO", "procnto", "QNX Neutrino 8.0 boot complete"),
        line(2, 410, 1, "INFO", "io-pkt", "network stack online, eth0 link up"),
        line(3, 512, 1, "INFO", "devb-ram", "ram disk mounted at /dev/ram0"),
        line(4, 620, 1, "INFO", "sensorhub", "imu calibrated, bias within tolerance"),
        line(5, 620, 2, "DEBUG1", "sensorhub", "sample rate set to 200 Hz"),
        line(9, 700, 1, "NOTICE", "ota-agent", "update check: already current"),
        line(14, 620, 1, "INFO", "sensorhub", "temperature nominal at 41 C"),
        line(20, 410, 1, "INFO", "io-pkt", "dhcp lease renewed for 192.168.1.50"),
        line(31, 800, 1, "INFO", "telemetry", "uplink batch of 128 records sent"),
        line(45, 620, 1, "DEBUG1", "sensorhub", "fifo depth 3, no drops"),
        line(58, 800, 1, "INFO", "telemetry", "heartbeat ok, rtt 12 ms"),
    ]
    rows.append(line(5, 620, 1, "INFO", "sensorhub",
                     "temperature nominal at 42 C", minute=1))
    rows.append(line(30, 800, 1, "INFO", "telemetry",
                     "uplink batch of 131 records sent", minute=1))
    return "\n".join(rows) + "\n"


def fault():
    rows = [
        line(1, 1, 1, "INFO", "procnto", "QNX Neutrino 8.0 boot complete"),
        line(2, 410, 1, "INFO", "io-pkt", "network stack online, eth0 link up"),
        line(3, 620, 1, "INFO", "sensorhub", "imu calibrated, bias within tolerance"),
        line(6, 620, 2, "WARNING", "sensorhub", "i2c bus latency rising, 8 ms"),
        line(8, 620, 2, "ERROR", "sensorhub", "i2c read timeout on bus 1, retrying"),
        line(9, 620, 2, "CRITICAL", "sensorhub", "imu stream stalled, watchdog bite imminent"),
        line(10, 620, 1, "ERROR", "sensorhub", "watchdog timeout, restarting sensorhub"),
    ]
    # error burst: 6 errors inside 10 seconds
    for i in range(6):
        rows.append(line(12 + i, 620, 2, "ERROR", "sensorhub",
                         f"i2c read timeout on bus 1, retry {i + 1}"))
    # repeating fault (same signature, volatile numbers differ)
    for i in range(6):
        rows.append(line(25 + i * 2, 900, 1, "ERROR", "canbus",
                         f"can frame dropped, error counter {40 + i * 7}"))
    rows += [
        line(40, 410, 1, "WARNING", "io-pkt", "eth0 link flap detected"),
        line(44, 700, 1, "ERROR", "ota-agent", "download failed, checksum mismatch"),
        line(50, 620, 1, "CRITICAL", "sensorhub", "deadline missed for control loop, 14 ms late"),
    ]
    # silent gap > 60s, then recovery
    rows.append(line(10, 1, 1, "INFO", "procnto",
                     "slogger2 buffer overwritten, messages dropped", minute=3))
    rows.append(line(12, 620, 1, "INFO", "sensorhub",
                     "imu stream recovered after restart", minute=3))
    rows.append(line(20, 800, 1, "NOTICE", "telemetry",
                     "uplink resumed, backlog 2048 records", minute=3))
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    (HERE / "boot-healthy.log").write_text(healthy(), encoding="utf-8")
    (HERE / "sensor-fault.log").write_text(fault(), encoding="utf-8")
    print("wrote boot-healthy.log and sensor-fault.log")
