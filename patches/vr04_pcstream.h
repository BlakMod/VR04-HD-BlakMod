// BlakMod VR04 HD — Low-latency PC-to-Goggles HEVC Stream Receiver (TCP port 8089)
// Receives raw HEVC Annex-B frames from PC over USB RNDIS and feeds them directly
// into the AR9311 Wave5 hardware decoder (zero-copy DMA-BUF -> 1920x1080@60Hz).
// Zero CPU / zero RAM overhead when no PC client is connected.
#pragma once

#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <thread>
#include <vector>

class BmPcStream {
public:
    using StateFn = std::function<void(bool active)>;
    using ReadyFn = std::function<bool()>;
    using FailedFn = std::function<bool()>;
    using FeedFn = std::function<void(uint8_t* data, int len, uint64_t pts, uint8_t nal, bool key)>;

    BmPcStream(StateFn on_state, ReadyFn is_ready, FailedFn is_failed, FeedFn on_feed, uint16_t port = 8089)
        : on_state_(std::move(on_state)),
          is_ready_(std::move(is_ready)),
          is_failed_(std::move(is_failed)),
          on_feed_(std::move(on_feed)),
          port_(port) {
        running_.store(true);
        th_ = std::thread([this] { run(); });
    }

    ~BmPcStream() {
        running_.store(false);
        if (lfd_ >= 0) {
            shutdown(lfd_, SHUT_RDWR);
            close(lfd_);
            lfd_ = -1;
        }
        if (th_.joinable()) th_.join();
    }

    bool active() const { return active_.load(std::memory_order_relaxed); }

private:
    static bool recv_exact(int fd, void* dst, size_t n, const std::atomic<bool>& running) {
        uint8_t* p = static_cast<uint8_t*>(dst);
        size_t got = 0;
        while (got < n && running.load(std::memory_order_relaxed)) {
            struct pollfd pf{fd, POLLIN, 0};
            int pr = poll(&pf, 1, 200);
            if (pr == 0) continue;
            if (pr < 0) {
                if (errno == EINTR) continue;
                return false;
            }
            ssize_t k = recv(fd, p + got, n - got, 0);
            if (k <= 0) {
                if (k < 0 && errno == EINTR) continue;
                return false;
            }
            got += size_t(k);
        }
        return got == n;
    }

    static uint64_t now_us() {
        using namespace std::chrono;
        return uint64_t(duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count());
    }

    void run() {
        lfd_ = socket(AF_INET, SOCK_STREAM, 0);
        if (lfd_ < 0) return;
        int one = 1;
        setsockopt(lfd_, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
        sockaddr_in addr{};
        addr.sin_family = AF_INET;
        addr.sin_addr.s_addr = htonl(INADDR_ANY);
        addr.sin_port = htons(port_);
        if (bind(lfd_, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0 || listen(lfd_, 1) < 0) {
            close(lfd_);
            lfd_ = -1;
            return;
        }
        printf("pcstream: listening on TCP port %u\n", unsigned(port_));
        fflush(stdout);

        std::vector<uint8_t> buf;
        while (running_.load(std::memory_order_relaxed)) {
            struct pollfd pf{lfd_, POLLIN, 0};
            int pr = poll(&pf, 1, 200);
            if (pr <= 0) continue;
            int cfd = accept(lfd_, nullptr, nullptr);
            if (cfd < 0) continue;

            int nodelay = 1;
            int rcvbuf = 262144;
            setsockopt(cfd, IPPROTO_TCP, TCP_NODELAY, &nodelay, sizeof(nodelay));
            setsockopt(cfd, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof(rcvbuf));

            printf("pcstream: client connected — switching Wave5 decoder to PC stream\n");
            fflush(stdout);
            active_.store(true, std::memory_order_relaxed);
            on_state_(true);

            // Wait up to 2s for Wave5 hardware decoder to enter playback mode
            uint64_t t_wait = now_us();
            while (running_.load(std::memory_order_relaxed) && !is_ready_() && !is_failed_() &&
                   (now_us() - t_wait) < 2000000ULL) {
                usleep(10000);
            }

            if (is_ready_()) {
                uint64_t t0 = now_us();
                uint64_t frames = 0;
                uint8_t hdr[6];
                while (running_.load(std::memory_order_relaxed) && !is_failed_()) {
                    if (!recv_exact(cfd, hdr, sizeof(hdr), running_)) break;
                    uint32_t len = uint32_t(hdr[0]) | (uint32_t(hdr[1]) << 8) |
                                   (uint32_t(hdr[2]) << 16) | (uint32_t(hdr[3]) << 24);
                    uint8_t nal = hdr[4];
                    bool key = (hdr[5] & 1u) != 0;
                    if (len == 0 || len > 2 * 1024 * 1024) break;
                    if (buf.size() < len) buf.resize(len);
                    if (!recv_exact(cfd, buf.data(), len, running_)) break;
                    uint64_t pts = now_us() - t0;
                    on_feed_(buf.data(), int(len), pts, nal, key);
                    ++frames;
                }
                printf("pcstream: client disconnected after %llu packets\n", (unsigned long long)frames);
                fflush(stdout);
            } else {
                printf("pcstream: decoder did not become ready\n");
                fflush(stdout);
            }

            close(cfd);
            on_state_(false);
            active_.store(false, std::memory_order_relaxed);
            buf.clear();
            buf.shrink_to_fit();
        }
    }

    StateFn on_state_;
    ReadyFn is_ready_;
    FailedFn is_failed_;
    FeedFn on_feed_;
    uint16_t port_;
    int lfd_{-1};
    std::atomic<bool> running_{false};
    std::atomic<bool> active_{false};
    std::thread th_;
};
