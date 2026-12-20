// SPDX-License-Identifier: MIT
// Lightweight HD <-> Analog physical button switcher for BetaFPV VR04 HD (fpvOS).
// Watches /dev/input/event0 (p1-goggle-keys) passively (0% CPU via poll()).
// Holding BACK (KEY_BACK = 158) for 2.5 seconds toggles between fpvOS HD and AnalogAscention.
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define DEV_PATH     "/dev/input/event0"
#define CTL_PATH     "/usr/sbin/vr04-analog-ctl"
#define SD_CTL_PATH  "/mnt/sd/analog/vr04-analog-ctl"
#define KEY_TOGGLE   158   // KEY_BACK on p1-goggle-keys
#define HOLD_MS      2500
#define COOLDOWN_MS  5000

static volatile sig_atomic_t running = 1;
static void on_sig(int s) { (void)s; running = 0; }

static int64_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void trigger_toggle(void) {
    const char *ctl = (access(CTL_PATH, X_OK) == 0) ? CTL_PATH : SD_CTL_PATH;
    fprintf(stderr, "vr04-mode-switch: BACK held %dms -> running %s toggle\n", HOLD_MS, ctl);
    fflush(stderr);
    pid_t pid = fork();
    if (pid == 0) {
        setsid();
        execl("/bin/sh", "sh", ctl, "toggle", (char *)NULL);
        _exit(127);
    } else if (pid > 0) {
        int st = 0;
        waitpid(pid, &st, 0);
        fprintf(stderr, "vr04-mode-switch: toggle finished (rc=%d)\n", WIFEXITED(st) ? WEXITSTATUS(st) : -1);
        fflush(stderr);
    }
}

int main(void) {
    signal(SIGTERM, on_sig);
    signal(SIGINT, on_sig);
    signal(SIGCHLD, SIG_DFL);

    int fd = -1;
    int held = 0;
    int fired = 0;
    int64_t press_t = 0;
    int64_t cooldown_until = 0;

    fprintf(stderr, "vr04-mode-switch: started (hold BACK %.1fs to toggle HD <-> Analog)\n", HOLD_MS / 1000.0);
    fflush(stderr);

    while (running) {
        if (fd < 0) {
            fd = open(DEV_PATH, O_RDONLY | O_NONBLOCK);
            if (fd < 0) {
                usleep(500000);
                continue;
            }
        }
        int timeout_ms = -1;
        if (held && !fired) {
            int64_t rem = (press_t + HOLD_MS) - now_ms();
            timeout_ms = (rem > 0) ? (int)rem : 0;
        }
        struct pollfd pfd = { .fd = fd, .events = POLLIN };
        int pr = poll(&pfd, 1, timeout_ms);
        if (pr < 0) {
            if (errno == EINTR) continue;
            close(fd); fd = -1;
            continue;
        }
        int64_t t = now_ms();
        if (pr > 0 && (pfd.revents & POLLIN)) {
            struct input_event ev;
            while (read(fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
                if (ev.type == EV_KEY && ev.code == KEY_TOGGLE) {
                    if (ev.value == 1) {
                        if (!held) { held = 1; fired = 0; press_t = t; }
                    } else if (ev.value == 0) {
                        held = 0; fired = 0;
                    }
                } else if (ev.type == EV_KEY && ev.value == 1 && ev.code != KEY_TOGGLE) {
                    // Another button pressed: cancel hold
                    held = 0; fired = 0;
                }
            }
        }
        if (held && !fired && (t - press_t) >= HOLD_MS) {
            fired = 1;
            if (t >= cooldown_until) {
                trigger_toggle();
                cooldown_until = now_ms() + COOLDOWN_MS;
            }
        }
    }
    if (fd >= 0) close(fd);
    return 0;
}
