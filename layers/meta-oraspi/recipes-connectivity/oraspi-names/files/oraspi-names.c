/*
 * Make the board reachable by name on the local network: answer multicast DNS
 * questions for HOSTNAME.local with the board's IPv4 address (RFC 6762, only
 * what a name lookup needs). Runs as an unprivileged user.
 */
#include <arpa/inet.h>
#include <ctype.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <netinet/in.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define MDNS_ADDR "224.0.0.251"
#define MDNS_PORT 5353
#define TYPE_A 1
#define TYPE_AAAA 28
#define TYPE_NSEC 47
#define TYPE_ANY 255

static char name[80];            /* "pizero.local" */
static unsigned char wire[82];   /* the same as DNS labels */
static size_t wire_len;

/* Join the mDNS group on every interface that has an IPv4 address. Called
 * again and again: the network can come up later. */
static void join(int s)
{
    struct ifaddrs *list, *i;
    struct ip_mreq m;

    if (getifaddrs(&list) < 0)
        return;
    for (i = list; i; i = i->ifa_next) {
        if (!i->ifa_addr || i->ifa_addr->sa_family != AF_INET || (i->ifa_flags & IFF_LOOPBACK))
            continue;
        m.imr_multiaddr.s_addr = inet_addr(MDNS_ADDR);
        m.imr_interface = ((struct sockaddr_in *)i->ifa_addr)->sin_addr;
        setsockopt(s, IPPROTO_IP, IP_ADD_MEMBERSHIP, &m, sizeof(m));
    }
    freeifaddrs(list);
}

/* Read the name at *off as lower case "a.b". Returns 0 on success. */
static int read_name(const unsigned char *p, size_t len, size_t *off, char *out, size_t max)
{
    size_t o = *off, n = 0;
    int jumps = 0, moved = 0;

    for (;;) {
        if (o >= len)
            return -1;
        unsigned c = p[o];
        if (c == 0) {
            o++;
            break;
        }
        if ((c & 0xc0) == 0xc0) {
            if (o + 1 >= len || ++jumps > 8)
                return -1;
            if (!moved)
                *off = o + 2;
            moved = 1;
            o = (c & 0x3f) << 8 | p[o + 1];
            continue;
        }
        if (c > 63 || o + 1 + c > len || n + c + 2 > max)
            return -1;
        if (n)
            out[n++] = '.';
        for (unsigned k = 0; k < c; k++)
            out[n++] = tolower(p[o + 1 + k]);
        o += 1 + c;
    }
    out[n] = 0;
    if (!moved)
        *off = o;
    return 0;
}

/* The address this board uses to reach the sender. */
static int local_addr(const struct sockaddr_in *peer, struct in_addr *out)
{
    struct sockaddr_in a;
    socklen_t n = sizeof(a);
    int s = socket(AF_INET, SOCK_DGRAM, 0), r = -1;

    if (s < 0)
        return -1;
    if (connect(s, (const struct sockaddr *)peer, sizeof(*peer)) == 0 &&
        getsockname(s, (struct sockaddr *)&a, &n) == 0) {
        *out = a.sin_addr;
        r = 0;
    }
    close(s);
    return r;
}

/* True when the sender is on the network of the interface with our address. */
static int on_link(const struct in_addr *from, const struct in_addr *me)
{
    struct ifaddrs *list, *i;
    int found = 0;

    if (getifaddrs(&list) < 0)
        return 0;
    for (i = list; i && !found; i = i->ifa_next) {
        if (!i->ifa_addr || i->ifa_addr->sa_family != AF_INET || !i->ifa_netmask)
            continue;
        if (((struct sockaddr_in *)i->ifa_addr)->sin_addr.s_addr != me->s_addr)
            continue;
        found = !((from->s_addr ^ me->s_addr) & ((struct sockaddr_in *)i->ifa_netmask)->sin_addr.s_addr);
    }
    freeifaddrs(list);
    return found;
}

static size_t put16(unsigned char *p, unsigned v)
{
    p[0] = v >> 8;
    p[1] = v;
    return 2;
}

/* Append a record for our name. Returns the new length. */
static size_t record(unsigned char *r, size_t n, unsigned type, unsigned cls, unsigned ttl,
                     const struct in_addr *me)
{
    memcpy(r + n, wire, wire_len);
    n += wire_len;
    n += put16(r + n, type);
    n += put16(r + n, cls);
    n += put16(r + n, 0);
    n += put16(r + n, ttl);
    if (type == TYPE_A) {
        n += put16(r + n, 4);
        memcpy(r + n, me, 4);
        return n + 4;
    }
    /* NSEC: the name has an A record and nothing else (no IPv6 address). */
    n += put16(r + n, wire_len + 3);
    memcpy(r + n, wire, wire_len);
    n += wire_len;
    r[n++] = 0;
    r[n++] = 1;
    r[n++] = 0x40;
    return n;
}

static void mdns(int s)
{
    unsigned char q[1500], r[512];
    char qname[256];
    struct sockaddr_in from, to;
    socklen_t fl = sizeof(from);
    struct in_addr me;
    size_t off = 12, n;
    unsigned qtype, qclass, count, want_a = 0, want_aaaa = 0, unicast = 0, first = 0;
    ssize_t len = recvfrom(s, q, sizeof(q), 0, (struct sockaddr *)&from, &fl);

    /* Only standard queries. */
    if (len < 12 || (q[2] & 0xf8))
        return;
    /* One packet can ask for the IPv4 and the IPv6 address together. */
    count = q[4] << 8 | q[5];
    for (unsigned i = 0; i < count && i < 16; i++) {
        if (read_name(q, len, &off, qname, sizeof(qname)) < 0 || off + 4 > (size_t)len)
            break;
        qtype = q[off] << 8 | q[off + 1];
        qclass = q[off + 2] << 8 | q[off + 3];
        off += 4;
        if (strcmp(qname, name) || ((qclass & 0x7fff) != 1 && (qclass & 0x7fff) != 255))
            continue;
        if (qtype != TYPE_A && qtype != TYPE_AAAA && qtype != TYPE_ANY)
            continue;
        if (!first)
            first = qtype;
        if (qtype == TYPE_AAAA)
            want_aaaa = 1;
        else
            want_a = 1;
        if (qclass & 0x8000)
            unicast = 1;
    }
    if (!first || local_addr(&from, &me) < 0)
        return;
    /* Names of the local network are for the local network: no answer goes to an address behind a router. */
    if (!on_link(&from.sin_addr, &me))
        return;

    /* A sender that is not an mDNS responder gets a plain DNS answer back. */
    int legacy = ntohs(from.sin_port) != MDNS_PORT;
    unsigned cls = legacy ? 1 : 0x8001, ttl = legacy ? 10 : 120;

    memset(r, 0, 12);
    r[2] = 0x84;
    n = 12;
    if (legacy) {
        r[0] = q[0];
        r[1] = q[1];
        r[5] = 1;
        memcpy(r + n, wire, wire_len);
        n += wire_len;
        n += put16(r + n, first);
        n += put16(r + n, 1);
        want_a = first != TYPE_AAAA;
        want_aaaa = !want_a;
    }
    /* Answers, then the address as an extra record when only IPv6 was asked. */
    if (want_a)
        n = record(r, n, TYPE_A, cls, ttl, &me);
    if (want_aaaa)
        n = record(r, n, TYPE_NSEC, cls, ttl, &me);
    r[7] = want_a + want_aaaa;
    if (!want_a) {
        n = record(r, n, TYPE_A, cls, ttl, &me);
        r[11] = 1;
    }

    to = from;
    if (!legacy && !unicast) {
        to.sin_addr.s_addr = inet_addr(MDNS_ADDR);
        to.sin_port = htons(MDNS_PORT);
        setsockopt(s, IPPROTO_IP, IP_MULTICAST_IF, &me, sizeof(me));
    }
    sendto(s, r, n, 0, (struct sockaddr *)&to, sizeof(to));
}

static int listener(int port)
{
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(port) };
    int one = 1, s = socket(AF_INET, SOCK_DGRAM, 0);

    if (s < 0)
        return -1;
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    if (bind(s, (struct sockaddr *)&a, sizeof(a)) < 0) {
        close(s);
        return -1;
    }
    return s;
}

int main(void)
{
    char host[64];
    struct pollfd fd;
    struct timespec now;
    time_t joined = 0;
    unsigned char ttl = 255;
    size_t n;

    if (gethostname(host, sizeof(host)) < 0 || !host[0] || strchr(host, '.')) {
        fprintf(stderr, "oraspi-names: the host name must be one label\n");
        return 1;
    }
    host[sizeof(host) - 1] = 0;
    for (n = 0; host[n]; n++)
        host[n] = tolower(host[n]);
    snprintf(name, sizeof(name), "%s.local", host);
    wire[0] = n;
    memcpy(wire + 1, host, n);
    memcpy(wire + 1 + n, "\5local", 7);
    wire_len = n + 8;

    fd.fd = listener(MDNS_PORT);
    if (fd.fd < 0) {
        perror("oraspi-names: bind");
        return 1;
    }
    fd.events = POLLIN;
    setsockopt(fd.fd, IPPROTO_IP, IP_MULTICAST_TTL, &ttl, sizeof(ttl));

    for (;;) {
        /* Every two seconds, however many packets come. */
        clock_gettime(CLOCK_MONOTONIC, &now);
        if (!joined || now.tv_sec - joined >= 2) {
            join(fd.fd);
            joined = now.tv_sec ? now.tv_sec : 1;
        }
        if (poll(&fd, 1, 2000) > 0 && (fd.revents & POLLIN))
            mdns(fd.fd);
    }
}
