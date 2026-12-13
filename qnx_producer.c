/*
 * qnx_producer.c — original QNX 8.0 slog2 producer example for SlogScope.
 *
 * Emits a short healthy-then-faulty sequence into a slog2 buffer named
 * "sensorhub" so a developer with QNX SDP 8.0 can capture a real log with
 * slog2info on QEMU / Raspberry Pi 5 and analyze it on the host:
 *
 *   (target) ./qnx_producer && slog2info -S > /tmp/boot.log
 *   (host)   python3 slogscope.py analyze boot.log --out out
 *
 * Build with the QNX toolchain (see README.md in this folder):
 *   qcc -Vgcc_ntoaarch64le -o qnx_producer qnx_producer.c -lslog2
 *
 * MIT licensed. Written for the QNX Global Hackathon 2026.
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/slog2.h>

int main(void)
{
    slog2_buffer_t buffer;
    slog2_buffer_set_config_t config;

    config.buffer_set_name = "sensorhub";
    config.num_buffers = 1;
    config.verbosity_level = SLOG2_INFO;
    config.buffer_config[0].buffer_name = "sensorhub";
    config.buffer_config[0].num_pages = 8;

    if (slog2_register(&config, &buffer, 0) == -1) {
        perror("slog2_register");
        return EXIT_FAILURE;
    }

    /* Healthy phase */
    slog2f(buffer, 0, SLOG2_INFO, "imu calibrated, bias within tolerance");
    slog2f(buffer, 0, SLOG2_INFO, "sample rate set to 200 Hz");
    sleep(1);
    slog2f(buffer, 0, SLOG2_INFO, "temperature nominal at 41 C");

    /* Fault phase: escalation WARNING -> ERROR -> CRITICAL, then a burst.
       This is exactly the pattern SlogScope flags on the host. */
    slog2f(buffer, 0, SLOG2_WARNING, "i2c bus latency rising, 8 ms");
    slog2f(buffer, 0, SLOG2_ERROR, "i2c read timeout on bus 1, retrying");
    slog2f(buffer, 0, SLOG2_CRITICAL, "imu stream stalled, watchdog bite imminent");
    for (int retry = 1; retry <= 6; retry++) {
        slog2f(buffer, 0, SLOG2_ERROR,
               "i2c read timeout on bus 1, retry %d", retry);
    }
    slog2f(buffer, 0, SLOG2_INFO, "imu stream recovered after restart");

    printf("qnx_producer: sequence logged. Capture it with: slog2info -S\n");
    return EXIT_SUCCESS;
}
