/* SPDX-License-Identifier: MIT
 * BlakMod VR04 HD zero-overhead USB screen capture tap (TCP port 8088).
 * Shared header-only implementation for both kestrel-gnd (C++) and aa-vr04 (C).
 *
 * When no recorder client is connected:
 *   - 0% CPU on display/video threads (single atomic check)
 *   - 0 bytes of frame staging/diff RAM allocated
 * When a client connects:
 *   - Lazily allocates only ui_stage + ui_prev (two-pass streaming span sender,
 *     no giant local_ui or span_buf copies -> low RAM footprint on 148MB AR9311).
 *   - Runs in a SCHED_OTHER background thread; trylock ensures display never stalls.
 */
#ifndef VR04_SCREENTAP_H
#define VR04_SCREENTAP_H

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#ifdef __cplusplus
extern "C" {
#endif

#define BM_TAP_PORT          8088
#define BM_KIND_HD_UI_SPAN   1
#define BM_KIND_ANALOG_I420  2
#define BM_KIND_ANALOG_NV12  3
#define BM_KIND_ANALOG_OSD   4
#define BM_KIND_OSD_HIDE     5
#define BM_KIND_KEEPALIVE    6

typedef struct __attribute__((packed)) {
    char     magic[4];    /* "BMFR" */
    uint16_t width;
    uint16_t height;
    uint8_t  kind;
    uint8_t  flags;       /* bit 0 = keyframe */
    uint16_t reserved;
    uint32_t payload_len;
} bm_frame_hdr_t;

typedef struct {
    int started;
    volatile int stop_req;
    volatile int has_client;
    volatile int need_ui_kf;
    volatile int need_osd_kf;
    int listen_fd;
    int port;
    pthread_t thr;
    pthread_mutex_t mu;
    pthread_cond_t cv;

    /* Slot 0: BGRA UI/OSD (HD UI or Analog OSD) */
    int      ui_pending;  /* 0=idle (producer may write), 1=ready (sender owns ui_stage) */
    uint8_t  ui_kind;
    int      ui_w, ui_h;
    uint32_t *ui_stage;
    size_t   ui_stage_cap;
    uint32_t *ui_prev;
    size_t   ui_prev_cap;
    int      ui_prev_w, ui_prev_h;
    uint8_t  ui_prev_kind;

    /* Slot 1: Analog YUV video (I420 or NV12) */
    int      vid_pending; /* 0=idle, 1=ready (sender owns vid_stage) */
    uint8_t  vid_kind;
    int      vid_w, vid_h;
    uint8_t  *vid_stage;
    size_t   vid_stage_cap;
    size_t   vid_len;
    int64_t  last_vid_ms;

    /* Slot 2: OSD hide notification */
    int      osd_hide_pending;
} bm_tap_state_t;

static bm_tap_state_t g_bm_tap;

static inline int64_t bm_tap_now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static inline int bm_tap_active(void) {
    return __atomic_load_n(&g_bm_tap.has_client, __ATOMIC_RELAXED) != 0;
}

static inline int bm_tap_needs_ui_keyframe(void) {
    return __atomic_load_n(&g_bm_tap.need_ui_kf, __ATOMIC_RELAXED) != 0;
}

static inline int bm_tap_needs_osd_keyframe(void) {
    return __atomic_load_n(&g_bm_tap.need_osd_kf, __ATOMIC_RELAXED) != 0;
}

static int bm_tap_send_all(int fd, const void *buf, size_t len) {
    const uint8_t *p = (const uint8_t *)buf;
    while (len > 0) {
        ssize_t n = send(fd, p, len, MSG_NOSIGNAL);
        if (n > 0) {
            p += n;
            len -= (size_t)n;
        } else if (n < 0 && errno == EINTR) {
            continue;
        } else if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            struct pollfd pfd;
            pfd.fd = fd;
            pfd.events = POLLOUT;
            int pr = poll(&pfd, 1, 2000);
            if (pr <= 0) return -1;
        } else {
            return -1;
        }
    }
    return 0;
}

static int bm_tap_send_hdr(int fd, uint8_t kind, uint8_t flags, uint16_t w, uint16_t h, uint32_t len) {
    bm_frame_hdr_t hdr;
    hdr.magic[0] = 'B'; hdr.magic[1] = 'M'; hdr.magic[2] = 'F'; hdr.magic[3] = 'R';
    hdr.width = w;
    hdr.height = h;
    hdr.kind = kind;
    hdr.flags = flags;
    hdr.reserved = 0;
    hdr.payload_len = len;
    return bm_tap_send_all(fd, &hdr, sizeof(hdr));
}

static int bm_tap_send_pkt(int fd, uint8_t kind, uint8_t flags, uint16_t w, uint16_t h,
                           const void *payload, uint32_t len) {
    if (bm_tap_send_hdr(fd, kind, flags, w, h, len) != 0) return -1;
    if (len > 0 && payload) {
        if (bm_tap_send_all(fd, payload, len) != 0) return -1;
    }
    return 0;
}

/* Pass 1: compute exact byte length of dirty spans (0 extra memory). */
static size_t bm_tap_measure_spans(const uint32_t *cur, const uint32_t *prev, size_t npx, int keyframe) {
    size_t total = 0, i = 0;
    if (keyframe) {
        while (i < npx) {
            while (i < npx && cur[i] == 0u) i++;
            if (i >= npx) break;
            size_t start = i;
            while (i < npx) {
                if (cur[i] == 0u && i + 3 < npx && cur[i+1] == 0u && cur[i+2] == 0u && cur[i+3] == 0u) break;
                i++;
            }
            total += 8 + (i - start) * 4;
        }
    } else {
        while (i < npx) {
            while (i < npx && cur[i] == prev[i]) i++;
            if (i >= npx) break;
            size_t start = i;
            while (i < npx) {
                if (cur[i] == prev[i] && i + 3 < npx && cur[i+1] == prev[i+1] && cur[i+2] == prev[i+2] && cur[i+3] == prev[i+3]) break;
                i++;
            }
            total += 8 + (i - start) * 4;
        }
    }
    return total;
}

/* Pass 2: stream spans directly over TCP and update prev in-place. */
static int bm_tap_stream_spans(int fd, uint8_t kind, uint16_t w, uint16_t h,
                               const uint32_t *cur, uint32_t *prev, size_t npx, int keyframe) {
    size_t plen = bm_tap_measure_spans(cur, prev, npx, keyframe);
    if (bm_tap_send_hdr(fd, kind, keyframe ? 1 : 0, w, h, (uint32_t)plen) != 0) return -1;

    size_t i = 0;
    if (keyframe) {
        while (i < npx) {
            size_t skip = 0;
            while (i < npx && cur[i] == 0u) { i++; skip++; }
            if (i >= npx) break;
            size_t start = i;
            while (i < npx) {
                if (cur[i] == 0u && i + 3 < npx && cur[i+1] == 0u && cur[i+2] == 0u && cur[i+3] == 0u) break;
                i++;
            }
            uint32_t sh[2] = { (uint32_t)skip, (uint32_t)(i - start) };
            if (bm_tap_send_all(fd, sh, 8) != 0) return -1;
            if (bm_tap_send_all(fd, cur + start, (size_t)sh[1] * 4) != 0) return -1;
        }
        memcpy(prev, cur, npx * 4);
    } else {
        while (i < npx) {
            size_t skip = 0;
            while (i < npx && cur[i] == prev[i]) { i++; skip++; }
            if (i >= npx) break;
            size_t start = i;
            while (i < npx) {
                if (cur[i] == prev[i] && i + 3 < npx && cur[i+1] == prev[i+1] && cur[i+2] == prev[i+2] && cur[i+3] == prev[i+3]) break;
                i++;
            }
            uint32_t sh[2] = { (uint32_t)skip, (uint32_t)(i - start) };
            if (bm_tap_send_all(fd, sh, 8) != 0) return -1;
            if (bm_tap_send_all(fd, cur + start, (size_t)sh[1] * 4) != 0) return -1;
            memcpy(prev + start, cur + start, (size_t)sh[1] * 4);
        }
    }
    return 0;
}

static void bm_tap_free_buffers_locked(void) {
    free(g_bm_tap.ui_stage); g_bm_tap.ui_stage = NULL; g_bm_tap.ui_stage_cap = 0;
    free(g_bm_tap.ui_prev);  g_bm_tap.ui_prev  = NULL; g_bm_tap.ui_prev_cap  = 0;
    g_bm_tap.ui_prev_w = g_bm_tap.ui_prev_h = 0; g_bm_tap.ui_prev_kind = 0;
    g_bm_tap.ui_pending = 0;
    free(g_bm_tap.vid_stage); g_bm_tap.vid_stage = NULL; g_bm_tap.vid_stage_cap = 0;
    g_bm_tap.vid_pending = 0;
    g_bm_tap.osd_hide_pending = 0;
}

static void *bm_tap_thread(void *arg) {
    (void)arg;
    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    pthread_setschedparam(pthread_self(), SCHED_OTHER, &sp);

    int lfd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (lfd < 0) return NULL;
    int one = 1;
    setsockopt(lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in sa;
    memset(&sa, 0, sizeof(sa));
    sa.sin_family = AF_INET;
    sa.sin_addr.s_addr = htonl(INADDR_ANY);
    sa.sin_port = htons((uint16_t)g_bm_tap.port);
    if (bind(lfd, (struct sockaddr *)&sa, sizeof(sa)) != 0 || listen(lfd, 2) != 0) {
        close(lfd);
        return NULL;
    }
    g_bm_tap.listen_fd = lfd;

    while (!__atomic_load_n(&g_bm_tap.stop_req, __ATOMIC_ACQUIRE)) {
        struct pollfd pfd;
        pfd.fd = lfd;
        pfd.events = POLLIN;
        int pr = poll(&pfd, 1, 250);
        if (pr <= 0) continue;

        int cfd = accept(lfd, NULL, NULL);
        if (cfd < 0) continue;
        int flags = fcntl(cfd, F_GETFL, 0);
        if (flags >= 0) fcntl(cfd, F_SETFL, flags | O_NONBLOCK);
        setsockopt(cfd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
        int sndbuf = 512 * 1024;
        setsockopt(cfd, SOL_SOCKET, SO_SNDBUF, &sndbuf, sizeof(sndbuf));

        pthread_mutex_lock(&g_bm_tap.mu);
        g_bm_tap.ui_prev_w = 0;
        g_bm_tap.ui_prev_h = 0;
        g_bm_tap.ui_prev_kind = 0;
        g_bm_tap.ui_pending = 0;
        g_bm_tap.vid_pending = 0;
        g_bm_tap.osd_hide_pending = 0;
        __atomic_store_n(&g_bm_tap.need_ui_kf, 1, __ATOMIC_RELEASE);
        __atomic_store_n(&g_bm_tap.need_osd_kf, 1, __ATOMIC_RELEASE);
        __atomic_store_n(&g_bm_tap.has_client, 1, __ATOMIC_RELEASE);
        pthread_mutex_unlock(&g_bm_tap.mu);

        int64_t last_send_ms = bm_tap_now_ms();

        while (!__atomic_load_n(&g_bm_tap.stop_req, __ATOMIC_ACQUIRE)) {
            struct pollfd cpfd;
            cpfd.fd = cfd;
            cpfd.events = POLLIN | POLLERR | POLLHUP;
            if (poll(&cpfd, 1, 0) > 0) {
                char tmp[16];
                ssize_t rn = recv(cfd, tmp, sizeof(tmp), MSG_DONTWAIT);
                if (rn == 0 || (rn < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) break;
            }

            int do_ui = 0, do_vid = 0, do_hide = 0;
            uint8_t ui_kind = 0, vid_kind = 0;
            int ui_w = 0, ui_h = 0, vid_w = 0, vid_h = 0;
            size_t vid_len = 0;

            pthread_mutex_lock(&g_bm_tap.mu);
            if (!g_bm_tap.ui_pending && !g_bm_tap.vid_pending && !g_bm_tap.osd_hide_pending) {
                struct timespec ts;
                clock_gettime(CLOCK_REALTIME, &ts);
                ts.tv_nsec += 100 * 1000000L;
                if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; }
                pthread_cond_timedwait(&g_bm_tap.cv, &g_bm_tap.mu, &ts);
            }
            if (g_bm_tap.osd_hide_pending) {
                do_hide = 1;
                g_bm_tap.osd_hide_pending = 0;
                g_bm_tap.ui_prev_w = 0;
            }
            if (g_bm_tap.ui_pending && g_bm_tap.ui_stage) {
                /* Sender exclusively owns ui_stage while ui_pending == 1 */
                ui_w = g_bm_tap.ui_w; ui_h = g_bm_tap.ui_h; ui_kind = g_bm_tap.ui_kind;
                do_ui = 1;
            }
            if (g_bm_tap.vid_pending && g_bm_tap.vid_stage) {
                /* Sender exclusively owns vid_stage while vid_pending == 1 */
                vid_w = g_bm_tap.vid_w; vid_h = g_bm_tap.vid_h;
                vid_kind = g_bm_tap.vid_kind; vid_len = g_bm_tap.vid_len;
                do_vid = 1;
            }
            pthread_mutex_unlock(&g_bm_tap.mu);

            int err = 0;
            if (do_hide && !err) {
                if (bm_tap_send_pkt(cfd, BM_KIND_OSD_HIDE, 0, 0, 0, NULL, 0) != 0) err = 1;
                else last_send_ms = bm_tap_now_ms();
            }
            if (do_vid && !err) {
                if (bm_tap_send_pkt(cfd, vid_kind, 1, (uint16_t)vid_w, (uint16_t)vid_h,
                                    g_bm_tap.vid_stage, (uint32_t)vid_len) != 0) err = 1;
                else last_send_ms = bm_tap_now_ms();
            }
            if (do_ui && !err) {
                size_t npx = (size_t)ui_w * (size_t)ui_h;
                int kf = (g_bm_tap.ui_prev_w != ui_w || g_bm_tap.ui_prev_h != ui_h || g_bm_tap.ui_prev_kind != ui_kind);
                if (g_bm_tap.ui_prev_cap < npx) {
                    uint32_t *nb = (uint32_t *)realloc(g_bm_tap.ui_prev, npx * 4);
                    if (!nb) err = 1;
                    else { g_bm_tap.ui_prev = nb; g_bm_tap.ui_prev_cap = npx; kf = 1; }
                }
                if (!err) {
                    if (bm_tap_stream_spans(cfd, ui_kind, (uint16_t)ui_w, (uint16_t)ui_h,
                                            g_bm_tap.ui_stage, g_bm_tap.ui_prev, npx, kf) != 0) err = 1;
                    else {
                        g_bm_tap.ui_prev_w = ui_w; g_bm_tap.ui_prev_h = ui_h; g_bm_tap.ui_prev_kind = ui_kind;
                        last_send_ms = bm_tap_now_ms();
                    }
                }
            }
            if (do_ui || do_vid) {
                pthread_mutex_lock(&g_bm_tap.mu);
                if (do_ui) g_bm_tap.ui_pending = 0;
                if (do_vid) g_bm_tap.vid_pending = 0;
                pthread_mutex_unlock(&g_bm_tap.mu);
            }
            if (err) break;
            if (!do_ui && !do_vid && !do_hide) {
                int64_t now = bm_tap_now_ms();
                if (now - last_send_ms >= 500) {
                    if (bm_tap_send_pkt(cfd, BM_KIND_KEEPALIVE, 0, 0, 0, NULL, 0) != 0) break;
                    last_send_ms = now;
                }
            }
        }

        close(cfd);

        pthread_mutex_lock(&g_bm_tap.mu);
        __atomic_store_n(&g_bm_tap.has_client, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&g_bm_tap.need_ui_kf, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&g_bm_tap.need_osd_kf, 0, __ATOMIC_RELEASE);
        bm_tap_free_buffers_locked();
        pthread_mutex_unlock(&g_bm_tap.mu);
    }

    close(lfd);
    g_bm_tap.listen_fd = -1;
    return NULL;
}

static inline void bm_tap_start(int port) {
    if (g_bm_tap.started) return;
    memset(&g_bm_tap, 0, sizeof(g_bm_tap));
    g_bm_tap.listen_fd = -1;
    g_bm_tap.port = port > 0 ? port : BM_TAP_PORT;
    pthread_mutex_init(&g_bm_tap.mu, NULL);
    pthread_cond_init(&g_bm_tap.cv, NULL);
    if (pthread_create(&g_bm_tap.thr, NULL, bm_tap_thread, NULL) == 0) {
        g_bm_tap.started = 1;
    }
}

static inline void bm_tap_stop(void) {
    if (!g_bm_tap.started) return;
    __atomic_store_n(&g_bm_tap.stop_req, 1, __ATOMIC_RELEASE);
    pthread_mutex_lock(&g_bm_tap.mu);
    pthread_cond_broadcast(&g_bm_tap.cv);
    pthread_mutex_unlock(&g_bm_tap.mu);
    pthread_join(g_bm_tap.thr, NULL);
    pthread_mutex_lock(&g_bm_tap.mu);
    bm_tap_free_buffers_locked();
    pthread_mutex_unlock(&g_bm_tap.mu);
    pthread_cond_destroy(&g_bm_tap.cv);
    pthread_mutex_destroy(&g_bm_tap.mu);
    g_bm_tap.started = 0;
}

/* Non-blocking submit of BGRA32 UI/OSD buffer. */
static inline void bm_tap_submit_bgra(uint8_t kind, const void *src, int w, int h, int stride_bytes) {
    if (!bm_tap_active() || !src || w <= 0 || h <= 0) return;
    if (pthread_mutex_trylock(&g_bm_tap.mu) != 0) return;
    if (!g_bm_tap.ui_pending) {
        size_t npx = (size_t)w * (size_t)h;
        if (g_bm_tap.ui_stage_cap < npx) {
            uint32_t *nb = (uint32_t *)realloc(g_bm_tap.ui_stage, npx * 4);
            if (nb) { g_bm_tap.ui_stage = nb; g_bm_tap.ui_stage_cap = npx; }
        }
        if (g_bm_tap.ui_stage && g_bm_tap.ui_stage_cap >= npx) {
            if (stride_bytes == w * 4) {
                memcpy(g_bm_tap.ui_stage, src, npx * 4);
            } else {
                const uint8_t *s = (const uint8_t *)src;
                uint8_t *d = (uint8_t *)g_bm_tap.ui_stage;
                for (int y = 0; y < h; y++) memcpy(d + (size_t)y * (size_t)w * 4, s + (size_t)y * (size_t)stride_bytes, (size_t)w * 4);
            }
            g_bm_tap.ui_w = w;
            g_bm_tap.ui_h = h;
            g_bm_tap.ui_kind = kind;
            g_bm_tap.ui_pending = 1;
            if (kind == BM_KIND_HD_UI_SPAN) __atomic_store_n(&g_bm_tap.need_ui_kf, 0, __ATOMIC_RELEASE);
            if (kind == BM_KIND_ANALOG_OSD) __atomic_store_n(&g_bm_tap.need_osd_kf, 0, __ATOMIC_RELEASE);
            pthread_cond_signal(&g_bm_tap.cv);
        }
    }
    pthread_mutex_unlock(&g_bm_tap.mu);
}

static inline void bm_tap_submit_osd_hide(void) {
    if (!bm_tap_active()) return;
    if (pthread_mutex_trylock(&g_bm_tap.mu) != 0) return;
    g_bm_tap.osd_hide_pending = 1;
    __atomic_store_n(&g_bm_tap.need_osd_kf, 0, __ATOMIC_RELEASE);
    pthread_cond_signal(&g_bm_tap.cv);
    pthread_mutex_unlock(&g_bm_tap.mu);
}

/* Non-blocking submit of planar YU12 (I420) or NV12 Analog video frame.
 * Throttled to ~15 fps and 2x2 subsampled when >=640x360 (~2.9 MB/s instead of 19 MB/s)
 * so USB RNDIS DMA never competes with the AR8030 50 MHz SDIO analog stream. */
static inline void bm_tap_submit_yuv(int is_yu12, const uint8_t *base, int w, int h,
                                     int buf_h, int pitch) {
    if (!bm_tap_active() || !base || w <= 0 || h <= 0) return;
    int64_t now = bm_tap_now_ms();
    if (now - g_bm_tap.last_vid_ms < 66) return;
    if (pthread_mutex_trylock(&g_bm_tap.mu) != 0) return;
    if (!g_bm_tap.vid_pending) {
        int sub = (w >= 640 && h >= 360) ? 1 : 0;
        int ow = sub ? (w / 2) : w;
        int oh = sub ? (h / 2) : h;
        ow &= ~1; oh &= ~1;
        int ocw = ow / 2, och = oh / 2;
        size_t y_sz = (size_t)ow * (size_t)oh;
        size_t total = y_sz + (size_t)ocw * (size_t)och * 2;
        if (g_bm_tap.vid_stage_cap < total) {
            uint8_t *nb = (uint8_t *)realloc(g_bm_tap.vid_stage, total);
            if (nb) { g_bm_tap.vid_stage = nb; g_bm_tap.vid_stage_cap = total; }
        }
        if (g_bm_tap.vid_stage && g_bm_tap.vid_stage_cap >= total) {
            uint8_t *dst = g_bm_tap.vid_stage;
            if (!sub) {
                for (int y = 0; y < oh; y++) {
                    memcpy(dst + (size_t)y * (size_t)ow, base + (size_t)y * (size_t)pitch, (size_t)ow);
                }
                if (is_yu12) {
                    int cpitch = pitch / 2;
                    const uint8_t *u_src = base + (size_t)pitch * (size_t)buf_h;
                    const uint8_t *v_src = u_src + (size_t)cpitch * (size_t)(buf_h / 2);
                    uint8_t *u_dst = dst + y_sz;
                    uint8_t *v_dst = u_dst + (size_t)ocw * (size_t)och;
                    for (int y = 0; y < och; y++) {
                        memcpy(u_dst + (size_t)y * (size_t)ocw, u_src + (size_t)y * (size_t)cpitch, (size_t)ocw);
                        memcpy(v_dst + (size_t)y * (size_t)ocw, v_src + (size_t)y * (size_t)cpitch, (size_t)ocw);
                    }
                    g_bm_tap.vid_kind = BM_KIND_ANALOG_I420;
                } else {
                    const uint8_t *uv_src = base + (size_t)pitch * (size_t)buf_h;
                    uint8_t *uv_dst = dst + y_sz;
                    for (int y = 0; y < och; y++) {
                        memcpy(uv_dst + (size_t)y * (size_t)ow, uv_src + (size_t)y * (size_t)pitch, (size_t)ow);
                    }
                    g_bm_tap.vid_kind = BM_KIND_ANALOG_NV12;
                }
            } else {
                /* Fast 2x2 subsampled I420 output (always outputs tight I420) */
                for (int y = 0; y < oh; y++) {
                    const uint8_t *srow = base + (size_t)(y * 2) * (size_t)pitch;
                    uint8_t *drow = dst + (size_t)y * (size_t)ow;
                    for (int x = 0; x < ow; x++) drow[x] = srow[x * 2];
                }
                uint8_t *u_dst = dst + y_sz;
                uint8_t *v_dst = u_dst + (size_t)ocw * (size_t)och;
                if (is_yu12) {
                    int cpitch = pitch / 2;
                    const uint8_t *u_src = base + (size_t)pitch * (size_t)buf_h;
                    const uint8_t *v_src = u_src + (size_t)cpitch * (size_t)(buf_h / 2);
                    for (int y = 0; y < och; y++) {
                        const uint8_t *su = u_src + (size_t)(y * 2) * (size_t)cpitch;
                        const uint8_t *sv = v_src + (size_t)(y * 2) * (size_t)cpitch;
                        uint8_t *du = u_dst + (size_t)y * (size_t)ocw;
                        uint8_t *dv = v_dst + (size_t)y * (size_t)ocw;
                        for (int x = 0; x < ocw; x++) { du[x] = su[x * 2]; dv[x] = sv[x * 2]; }
                    }
                } else {
                    const uint8_t *uv_src = base + (size_t)pitch * (size_t)buf_h;
                    for (int y = 0; y < och; y++) {
                        const uint8_t *suv = uv_src + (size_t)(y * 2) * (size_t)pitch;
                        uint8_t *du = u_dst + (size_t)y * (size_t)ocw;
                        uint8_t *dv = v_dst + (size_t)y * (size_t)ocw;
                        for (int x = 0; x < ocw; x++) { du[x] = suv[x * 4]; dv[x] = suv[x * 4 + 1]; }
                    }
                }
                g_bm_tap.vid_kind = BM_KIND_ANALOG_I420;
            }
            g_bm_tap.vid_w = ow;
            g_bm_tap.vid_h = oh;
            g_bm_tap.vid_len = total;
            g_bm_tap.vid_pending = 1;
            g_bm_tap.last_vid_ms = now;
            pthread_cond_signal(&g_bm_tap.cv);
        }
    }
    pthread_mutex_unlock(&g_bm_tap.mu);
}

#ifdef __cplusplus
}
#endif

#endif /* VR04_SCREENTAP_H */
