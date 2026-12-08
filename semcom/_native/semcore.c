/* semcore: portable native core of the semantic communication stack.
 *
 *  - Bit-precise binary arithmetic coder.
 *  - Context-mixing byte model (hashed order-N, word, field and match models,
 *    gated linear mixing, SSE) with exact undo, so every message is coded from
 *    the same primed state. Integer arithmetic only: encoder and decoder agree
 *    bit for bit on every platform.
 *  - Polar codes: Gaussian-approximation construction with shortening or
 *    puncturing for any length, CRC-aided successive-cancellation list decoding
 *    with copy-on-write path memory (O(L N log N)).
 *
 * No dynamic dependencies beyond libc/libm.
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define EXPORT __attribute__((visibility("default")))

/* ------------------------------------------------------------------ */
/* Logistic helpers (12-bit probability domain, stretch in [-2047,2047]) */

static int16_t STRETCH[4096];
static int tables_ready = 0;

static int squash(int d) {
    static const int t[33] = {1,    2,    3,    6,    10,   16,   27,   45,   73,   120,  194,
                              310,  488,  747,  1101, 1546, 2047, 2549, 2994, 3348, 3607, 3785,
                              3901, 3975, 4022, 4050, 4068, 4079, 4085, 4089, 4092, 4093, 4094};
    if (d > 2047) return 4095;
    if (d < -2047) return 1;
    int w = d & 127;
    d = (d >> 7) + 16;
    return (t[d] * (128 - w) + t[d + 1] * w + 64) >> 7;
}

static void init_tables(void) {
    if (tables_ready) return;
    int pi = 0;
    for (int x = -2047; x <= 2047; x++) {
        int v = squash(x);
        for (int i = pi; i <= v; i++) STRETCH[i] = (int16_t)x;
        pi = v + 1;
    }
    for (int i = pi; i < 4096; i++) STRETCH[i] = 2047;
    tables_ready = 1;
}

static inline int stretch(int p) { return STRETCH[p]; }

static inline uint32_t hash32(uint32_t a, uint32_t b) {
    uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA77u;
    h ^= h >> 15;
    h *= 0xC2B2AE3Du;
    return h ^ (h >> 13);
}

/* ------------------------------------------------------------------ */
/* Bit-precise binary arithmetic coder. P(1) given as 16-bit probability. */

typedef struct {
    uint32_t x1, x2, x;
    uint8_t *buf;
    long cap, pos; /* in bits */
    int overflow;
} Coder;

static inline void put_bit(Coder *c, int b) {
    if (c->pos >= c->cap) {
        c->overflow = 1;
        return;
    }
    if (b) c->buf[c->pos >> 3] |= (uint8_t)(0x80 >> (c->pos & 7));
    c->pos++;
}

static inline int get_bit(Coder *c) {
    if (c->pos >= c->cap) {
        c->pos++;
        return 0; /* reading beyond the stream yields zeros, as the flush assumes */
    }
    int b = (c->buf[c->pos >> 3] >> (7 - (c->pos & 7))) & 1;
    c->pos++;
    return b;
}

static void enc_init(Coder *c, uint8_t *buf, long cap_bits) {
    c->x1 = 0;
    c->x2 = 0xFFFFFFFFu;
    c->buf = buf;
    c->cap = cap_bits;
    c->pos = 0;
    c->overflow = 0;
    memset(buf, 0, (size_t)((cap_bits + 7) >> 3));
}

static void dec_init(Coder *c, const uint8_t *buf, long nbits) {
    c->x1 = 0;
    c->x2 = 0xFFFFFFFFu;
    c->buf = (uint8_t *)buf;
    c->cap = nbits;
    c->pos = 0;
    c->x = 0;
    for (int i = 0; i < 32; i++) c->x = (c->x << 1) | (uint32_t)get_bit(c);
}

static inline uint32_t split(Coder *c, int p16) {
    return c->x1 + (uint32_t)(((uint64_t)(c->x2 - c->x1) * (uint32_t)p16) >> 16);
}

static inline void enc_bit(Coder *c, int y, int p16) {
    uint32_t xm = split(c, p16);
    if (y)
        c->x2 = xm;
    else
        c->x1 = xm + 1;
    while (((c->x1 ^ c->x2) & 0x80000000u) == 0) {
        put_bit(c, c->x2 >> 31);
        c->x1 <<= 1;
        c->x2 = (c->x2 << 1) | 1;
    }
}

static inline int dec_bit(Coder *c, int p16) {
    uint32_t xm = split(c, p16);
    int y = c->x <= xm;
    if (y)
        c->x2 = xm;
    else
        c->x1 = xm + 1;
    while (((c->x1 ^ c->x2) & 0x80000000u) == 0) {
        c->x1 <<= 1;
        c->x2 = (c->x2 << 1) | 1;
        c->x = (c->x << 1) | (uint32_t)get_bit(c);
    }
    return y;
}

/* Emit the fewest bits b such that (b followed by zeros) lies in [x1, x2]. */
static void enc_flush(Coder *c) {
    for (int t = 0; t <= 32; t++) {
        uint32_t v = t == 0 ? 0 : (t == 32 ? c->x2 : (c->x2 & ~((1u << (32 - t)) - 1)));
        if (v >= c->x1) {
            for (int i = 0; i < t; i++) put_bit(c, (v >> (31 - i)) & 1);
            return;
        }
    }
}

/* ------------------------------------------------------------------ */
/* Context-mixing model */

#define NH 12     /* hashed context models */
#define NIN (NH + 3) /* + match (2) + bias */
#define MIX1 256
#define MIX2 512

typedef struct {
    uint32_t *p;
    uint32_t v;
} Undo;

typedef struct {
    int tbits;
    uint32_t tmask;
    uint32_t *t[NH]; /* 22-bit prob | 10-bit count */
    int32_t *w1, *w2;
    uint32_t *apm1, *apm2;
    uint32_t *mm;       /* match table: hash -> history position */
    int mmbits;
    uint32_t *mmsm;     /* match state map: 64 entries */
    uint32_t *eof;      /* end-of-message model */
    int eofbits;
    uint8_t *hist;
    long hlen, hcap;
    /* pristine copy for large transient messages */
    void *snap;
    size_t snapsize;
    long snaphlen;
    /* undo log */
    Undo *log;
    long nlog, caplog;
    int logging, overflowed;
    int lr; /* mixer learning rate */
    int limit; /* counter adaptation limit */
    /* per-message state */
    uint32_t c0, c4, c8, word, word1, fhash, rectype, prevfield, curfield;
    int bitpos, fi, pf, pos;
    uint32_t h[NH];
    uint32_t idx[NH];
    int st[NIN];
    int mixsel1, mixsel2;
    int pr1, pr2, prmix, apmi1, apmi2, apmw1, apmw2, pfinal;
    uint32_t mmhash;
    long mmptr;
    int mmlen, mmexp, mmsmi;
} CM;

static inline void wr32(CM *m, uint32_t *p, uint32_t v) {
    if (m->logging) {
        if (m->nlog < m->caplog) {
            m->log[m->nlog].p = p;
            m->log[m->nlog].v = *p;
            m->nlog++;
        } else {
            m->overflowed = 1;
        }
    }
    *p = v;
}

static size_t cm_tables_bytes(CM *m) {
    return (size_t)NH * (m->tmask + 1) * 4 + (size_t)MIX1 * NIN * 4 + (size_t)MIX2 * NIN * 4 +
           (size_t)65536 * 33 * 4 * 2 + ((size_t)1 << m->mmbits) * 4 + 64 * 4 +
           ((size_t)1 << m->eofbits) * 4;
}

EXPORT CM *cm_create(int tbits, int mmbits, int lr, int limit) {
    init_tables();
    CM *m = calloc(1, sizeof(CM));
    m->tbits = tbits;
    m->tmask = (1u << tbits) - 1;
    m->mmbits = mmbits;
    m->eofbits = 16;
    m->lr = lr;
    m->limit = limit;
    for (int i = 0; i < NH; i++) {
        m->t[i] = malloc((size_t)(m->tmask + 1) * 4);
        for (uint32_t j = 0; j <= m->tmask; j++) m->t[i][j] = 1u << 31;
    }
    m->w1 = malloc((size_t)MIX1 * NIN * 4);
    m->w2 = malloc((size_t)MIX2 * NIN * 4);
    for (int i = 0; i < MIX1 * NIN; i++) m->w1[i] = 1 << 14;
    for (int i = 0; i < MIX2 * NIN; i++) m->w2[i] = 1 << 14;
    m->apm1 = malloc((size_t)65536 * 33 * 4);
    m->apm2 = malloc((size_t)65536 * 33 * 4);
    for (int i = 0; i < 65536; i++)
        for (int j = 0; j < 33; j++) {
            uint32_t v = (uint32_t)squash((j - 16) * 128) * 16;
            m->apm1[i * 33 + j] = v << 16;
            m->apm2[i * 33 + j] = v << 16;
        }
    m->mm = calloc((size_t)1 << mmbits, 4);
    m->mmsm = malloc(64 * 4);
    for (int i = 0; i < 64; i++) m->mmsm[i] = 1u << 31;
    m->eof = malloc(((size_t)1 << m->eofbits) * 4);
    for (int i = 0; i < (1 << m->eofbits); i++) m->eof[i] = 1u << 31;
    m->hcap = 1 << 16;
    m->hist = malloc((size_t)m->hcap);
    m->hlen = 0;
    m->caplog = 1 << 22;
    m->log = malloc((size_t)m->caplog * sizeof(Undo));
    return m;
}

EXPORT void cm_free(CM *m) {
    if (!m) return;
    for (int i = 0; i < NH; i++) free(m->t[i]);
    free(m->w1);
    free(m->w2);
    free(m->apm1);
    free(m->apm2);
    free(m->mm);
    free(m->mmsm);
    free(m->eof);
    free(m->hist);
    free(m->log);
    free(m->snap);
    free(m);
}

/* Serialize every mutable table into one buffer (or back). */
static void cm_copy(CM *m, int to_snap) {
    size_t sz = cm_tables_bytes(m);
    if (to_snap && (!m->snap || m->snapsize != sz)) {
        free(m->snap);
        m->snap = malloc(sz);
        m->snapsize = sz;
    }
    uint8_t *s = m->snap;
#define CP(ptr, bytes)                                \
    do {                                              \
        if (to_snap)                                  \
            memcpy(s, (ptr), (bytes));                \
        else                                          \
            memcpy((ptr), s, (bytes));                \
        s += (bytes);                                 \
    } while (0)
    for (int i = 0; i < NH; i++) CP(m->t[i], (size_t)(m->tmask + 1) * 4);
    CP(m->w1, (size_t)MIX1 * NIN * 4);
    CP(m->w2, (size_t)MIX2 * NIN * 4);
    CP(m->apm1, (size_t)65536 * 33 * 4);
    CP(m->apm2, (size_t)65536 * 33 * 4);
    CP(m->mm, ((size_t)1 << m->mmbits) * 4);
    CP(m->mmsm, 64 * 4);
    CP(m->eof, ((size_t)1 << m->eofbits) * 4);
#undef CP
}

static void hist_push(CM *m, uint8_t b) {
    if (m->hlen >= m->hcap) {
        m->hcap *= 2;
        m->hist = realloc(m->hist, (size_t)m->hcap);
    }
    m->hist[m->hlen++] = b;
}

static void msg_begin(CM *m) {
    m->c0 = 1;
    m->c4 = m->c8 = m->word = m->word1 = 0;
    m->fhash = m->rectype = m->prevfield = m->curfield = 0;
    m->bitpos = m->fi = m->pf = m->pos = 0;
    m->mmhash = 0;
    m->mmlen = 0;
    m->mmptr = 0;
}

static inline uint32_t fieldid(CM *m) { return hash32(m->rectype, (uint32_t)m->fi); }

static void byte_contexts(CM *m) {
    uint32_t f = fieldid(m);
    uint32_t c1 = m->c4 & 0xff, c2 = m->c4 & 0xffff, c3 = m->c4 & 0xffffff;
    int pfb = m->pf < 24 ? m->pf : 24 + (m->pf > 40);
    m->h[0] = hash32(1, f);
    m->h[1] = hash32(2, hash32(f, c1));
    m->h[2] = hash32(3, hash32(f, c2));
    m->h[3] = hash32(4, hash32(f, c3));
    m->h[4] = hash32(5, m->c4);
    m->h[5] = hash32(6, hash32(m->c4, m->c8 & 0xffff));
    m->h[6] = hash32(7, hash32(f, m->word));
    m->h[7] = hash32(8, hash32(m->word, m->word1));
    m->h[8] = hash32(9, hash32(f, (uint32_t)pfb));
    m->h[9] = hash32(10, hash32(hash32(f, (uint32_t)pfb), m->prevfield));
    m->h[10] = hash32(11, hash32(f, hash32(c1, (uint32_t)pfb)));
    m->h[11] = hash32(12, hash32(m->c4 & 0xffff00, m->c8 & 0xff));
    m->mixsel2 = (int)((m->fi < 31 ? m->fi : 31) * 16 + (m->mmlen ? 8 : 0)) & (MIX2 / 2 - 1);
}

static int predict(CM *m) {
    uint32_t c0h = m->c0 * 0x2F0B4A27u;
    for (int i = 0; i < NH; i++) {
        m->idx[i] = hash32(m->h[i], c0h) & m->tmask;
        m->st[i] = stretch((int)(m->t[i][m->idx[i]] >> 20));
    }
    /* match model */
    m->mmexp = -1;
    if (m->mmlen > 0 && m->mmptr < m->hlen) {
        int eb = m->hist[m->mmptr];
        int expect_prefix = (eb + 256) >> (8 - m->bitpos);
        if ((uint32_t)expect_prefix == m->c0) m->mmexp = (eb >> (7 - m->bitpos)) & 1;
    }
    if (m->mmexp >= 0) {
        int l = m->mmlen < 31 ? m->mmlen : 31;
        m->mmsmi = l * 2 + m->mmexp;
        int s = stretch((int)(m->mmsm[m->mmsmi] >> 20));
        m->st[NH] = s;
        m->st[NH + 1] = m->mmexp ? l * 64 : -l * 64;
    } else {
        m->mmsmi = -1;
        m->st[NH] = 0;
        m->st[NH + 1] = 0;
    }
    m->st[NH + 2] = 256;
    /* two mixers */
    m->mixsel1 = (int)m->c0;
    int32_t *w1 = m->w1 + m->mixsel1 * NIN, *w2 = m->w2 + (m->mixsel2 + (m->bitpos >= 4 ? MIX2 / 2 : 0)) * NIN;
    int64_t d1 = 0, d2 = 0;
    for (int i = 0; i < NIN; i++) {
        d1 += (int64_t)m->st[i] * w1[i];
        d2 += (int64_t)m->st[i] * w2[i];
    }
    int o1 = (int)(d1 >> 16), o2 = (int)(d2 >> 16);
    if (o1 > 2047) o1 = 2047;
    if (o1 < -2047) o1 = -2047;
    if (o2 > 2047) o2 = 2047;
    if (o2 < -2047) o2 = -2047;
    m->pr1 = squash(o1);
    m->pr2 = squash(o2);
    int pr = squash((o1 + o2) >> 1);
    m->prmix = pr;
    /* SSE stages */
    int s = (stretch(pr) + 2048) * 32;
    int wt = s & 0xfff;
    int base1 = (int)((m->c0 | ((m->c4 & 0xff) << 8)) & 0xffff) * 33 + (s >> 12);
    int base2 = (int)((hash32(m->c0, m->c4 & 0xffff) ) & 0xffff) * 33 + (s >> 12);
    m->apmi1 = base1;
    m->apmi2 = base2;
    m->apmw1 = wt;
    int a1 = (int)(((uint64_t)(m->apm1[base1] >> 16) * (0x1000 - wt) + (uint64_t)(m->apm1[base1 + 1] >> 16) * wt) >> 16);
    int a2 = (int)(((uint64_t)(m->apm2[base2] >> 16) * (0x1000 - wt) + (uint64_t)(m->apm2[base2 + 1] >> 16) * wt) >> 16);
    int p = (2 * pr + a1 + a2 + 2) >> 2;
    if (p < 1) p = 1;
    if (p > 4095) p = 4095;
    m->pfinal = p;
    return p;
}

static const int DT[1024] = {0};
static int dt_tab[1024];
static int dt_ready = 0;

static inline void sm_update(CM *m, uint32_t *t, int y, int limit) {
    uint32_t v = *t;
    int n = (int)(v & 1023);
    int p = (int)(v >> 10);
    if (n < limit) v++;
    v += (uint32_t)(((((y << 22) - p) >> 3) * dt_tab[n]) & 0xfffffc00);
    wr32(m, t, v);
}

static void apm_update(CM *m, uint32_t *t, int i, int wt, int y) {
    /* move both interpolation neighbours toward y, weighted */
    int target = y ? 65535 : 0;
    for (int k = 0; k < 2; k++) {
        uint32_t v = t[i + k];
        int p = (int)(v >> 16);
        int wk = k ? wt : 0x1000 - wt;
        p += (int)(((int64_t)(target - p) * wk) >> 18);
        if (p < 16) p = 16;
        if (p > 65519) p = 65519;
        wr32(m, &t[i + k], (uint32_t)p << 16);
    }
}

static void update(CM *m, int y) {
    for (int i = 0; i < NH; i++) sm_update(m, &m->t[i][m->idx[i]], y, m->limit);
    if (m->mmsmi >= 0) sm_update(m, &m->mmsm[m->mmsmi], y, 1023);
    int err1 = ((y << 12) - m->pr1) * m->lr;
    int err2 = ((y << 12) - m->pr2) * m->lr;
    int32_t *w1 = m->w1 + m->mixsel1 * NIN, *w2 = m->w2 + (m->mixsel2 + (m->bitpos >= 4 ? MIX2 / 2 : 0)) * NIN;
    for (int i = 0; i < NIN; i++) {
        int d1 = (int)(((int64_t)m->st[i] * err1) >> 20);
        int d2 = (int)(((int64_t)m->st[i] * err2) >> 20);
        if (d1) wr32(m, (uint32_t *)&w1[i], (uint32_t)(w1[i] + d1));
        if (d2) wr32(m, (uint32_t *)&w2[i], (uint32_t)(w2[i] + d2));
    }
    apm_update(m, m->apm1, m->apmi1, m->apmw1, y);
    apm_update(m, m->apm2, m->apmi2, m->apmw1, y);
    /* advance bit state */
    m->c0 = (m->c0 << 1) | (uint32_t)y;
    m->bitpos++;
    if (m->bitpos == 8) {
        uint8_t b = (uint8_t)(m->c0 & 0xff);
        m->c8 = (m->c8 << 8) | (m->c4 >> 24);
        m->c4 = (m->c4 << 8) | b;
        m->c0 = 1;
        m->bitpos = 0;
        m->pos++;
        int alnum = (b >= 'a' && b <= 'z') || (b >= 'A' && b <= 'Z') || (b >= '0' && b <= '9') || b >= 128;
        if (alnum) {
            uint8_t lb = (b >= 'A' && b <= 'Z') ? (uint8_t)(b + 32) : b;
            m->word = hash32(m->word + 1, lb);
        } else if (m->word) {
            m->word1 = m->word;
            m->word = 0;
        }
        if (b == 0) {
            if (m->fi == 0) m->rectype = hash32(m->curfield, 77);
            m->prevfield = m->curfield;
            m->curfield = 0;
            m->fi++;
            m->pf = 0;
            m->word = m->word1 = 0;
        } else {
            m->curfield = hash32(m->curfield, b);
            m->pf++;
        }
        /* match model maintenance */
        hist_push(m, b);
        if (m->mmlen > 0 && m->mmptr < m->hlen - 1 && m->hist[m->mmptr] == b) {
            m->mmlen++;
            m->mmptr++;
        } else {
            m->mmlen = 0;
        }
        m->mmhash = hash32(m->mmhash * 0x2F0B4A27u + (m->pos < 6 ? (uint32_t)m->pos << 24 : 0), b);
        uint32_t key = hash32(m->c4, (m->pos < 4 ? (uint32_t)m->pos : 4u) | ((m->c8 & 0xff) << 8)) & ((1u << m->mmbits) - 1);
        if (m->mmlen == 0) {
            uint32_t cand = m->mm[key];
            if (cand > 0 && cand < m->hlen) {
                m->mmptr = cand;
                m->mmlen = 1;
            }
        }
        wr32(m, &m->mm[key], (uint32_t)m->hlen);
        byte_contexts(m);
    }
}

static void begin_transient(CM *m, int transient) {
    m->logging = transient;
    m->nlog = 0;
    m->overflowed = 0;
    m->snaphlen = m->hlen;
}

static void end_transient(CM *m) {
    if (!m->logging) return;
    if (m->overflowed) {
        cm_copy(m, 0);
    } else {
        for (long i = m->nlog - 1; i >= 0; i--) *m->log[i].p = m->log[i].v;
    }
    m->hlen = m->snaphlen;
    m->logging = 0;
    m->nlog = 0;
}

static void ensure_dt(void) {
    if (dt_ready) return;
    for (int i = 0; i < 1024; i++) dt_tab[i] = 16384 / (i + i + 3);
    dt_ready = 1;
    (void)DT;
}

/* Make the current tables the pristine state that transient coding returns to. */
EXPORT void cm_commit(CM *m) { cm_copy(m, 1); }

static void code_byte(CM *m, Coder *c, int encode, int *byte) {
    int b = encode ? *byte : 0;
    for (int i = 7; i >= 0; i--) {
        int p = predict(m);
        int p16 = p * 16;
        int y;
        if (encode) {
            y = (b >> i) & 1;
            enc_bit(c, y, p16);
        } else {
            y = dec_bit(c, p16);
            b = (b << 1) | y;
        }
        update(m, y);
    }
    if (!encode) *byte = b & 0xff;
}

/* End-of-message flag: PPM-like blend of a per-field counter and two contextual ones,
 * weighted by their confidence, so it is cheap both primed and from scratch. */
static int code_eof(CM *m, Coder *c, int encode, int y) {
    uint32_t f = fieldid(m), mask = (1u << m->eofbits) - 1;
    int pfb = m->pf < 30 ? m->pf : 30 + (m->pf > 60) + (m->pf > 120);
    uint32_t *t0 = &m->eof[hash32(f, 0x51u) & mask];
    uint32_t *t1 = &m->eof[hash32(hash32(f, m->c4 & 0xff), (uint32_t)pfb) & mask];
    uint32_t *t2 = &m->eof[hash32(hash32(f, m->c4 & 0xffff), (uint32_t)pfb + 1000u) & mask];
    int n1 = (int)(*t1 & 1023), n2 = (int)(*t2 & 1023);
    if (n1 > 8) n1 = 8;
    if (n2 > 8) n2 = 8;
    int s0 = stretch((int)(*t0 >> 20)), s1 = stretch((int)(*t1 >> 20)), s2 = stretch((int)(*t2 >> 20));
    int st = (s0 + s1 * n1 + 2 * s2 * n2) / (1 + n1 + 2 * n2);
    int p = squash(st) * 16;
    if (encode)
        enc_bit(c, y, p);
    else
        y = dec_bit(c, p);
    sm_update(m, t0, y, m->limit);
    sm_update(m, t1, y, m->limit);
    sm_update(m, t2, y, m->limit);
    return y;
}

/* Encode one message. transient=1 restores the model afterwards.
 * Returns number of bits written, or -1 if the output capacity overflowed. */
EXPORT long cm_encode(CM *m, const uint8_t *msg, long len, uint8_t *out, long cap_bits, int transient) {
    ensure_dt();
    Coder c;
    enc_init(&c, out, cap_bits);
    if (transient && !m->snap) cm_copy(m, 1);
    begin_transient(m, transient);
    msg_begin(m);
    byte_contexts(m);
    for (long i = 0; i < len; i++) {
        code_eof(m, &c, 1, 0);
        int b = msg[i];
        code_byte(m, &c, 1, &b);
    }
    code_eof(m, &c, 1, 1);
    enc_flush(&c);
    end_transient(m);
    return c.overflow ? -1 : c.pos;
}

/* Decode one message from nbits of input. Returns length, or -1 if longer than maxlen. */
EXPORT long cm_decode(CM *m, const uint8_t *in, long nbits, uint8_t *out, long maxlen, int transient, long *consumed) {
    ensure_dt();
    Coder c;
    dec_init(&c, in, nbits);
    if (transient && !m->snap) cm_copy(m, 1);
    begin_transient(m, transient);
    msg_begin(m);
    byte_contexts(m);
    long n = 0;
    while (1) {
        if (code_eof(m, &c, 0, 0)) break;
        if (n >= maxlen) {
            n = -1;
            break;
        }
        int b = 0;
        code_byte(m, &c, 0, &b);
        out[n++] = (uint8_t)b;
    }
    if (consumed) *consumed = c.pos - 32;
    end_transient(m);
    return n;
}

/* Corpus codec: a sequence of messages coded adaptively (state export / priming). */
EXPORT long cm_encode_corpus(CM *m, const uint8_t *data, const long *lens, long count, uint8_t *out, long cap_bits) {
    ensure_dt();
    Coder c;
    enc_init(&c, out, cap_bits);
    begin_transient(m, 0);
    long off = 0;
    for (long k = 0; k < count; k++) {
        msg_begin(m);
        byte_contexts(m);
        for (long i = 0; i < lens[k]; i++) {
            code_eof(m, &c, 1, 0);
            int b = data[off + i];
            code_byte(m, &c, 1, &b);
        }
        code_eof(m, &c, 1, 1);
        off += lens[k];
    }
    enc_flush(&c);
    return c.overflow ? -1 : c.pos;
}

EXPORT long cm_decode_corpus(CM *m, const uint8_t *in, long nbits, long count, uint8_t *out, long maxlen, long *lens) {
    ensure_dt();
    Coder c;
    dec_init(&c, in, nbits);
    begin_transient(m, 0);
    long n = 0;
    for (long k = 0; k < count; k++) {
        msg_begin(m);
        byte_contexts(m);
        long start = n;
        while (!code_eof(m, &c, 0, 0)) {
            if (n >= maxlen) return -1;
            int b = 0;
            code_byte(m, &c, 0, &b);
            out[n++] = (uint8_t)b;
        }
        lens[k] = n - start;
    }
    return n;
}

/* ------------------------------------------------------------------ */
/* CRC over bit arrays (MSB-first polynomial without the leading term). */

EXPORT uint32_t crc_bits(const uint8_t *bits, long n, uint32_t poly, int width) {
    /* All-ones init and final inversion: with a zero register an all-zero word would
     * always pass, so an erased input (which decodes to all zeros) would look valid. */
    uint32_t top = 1u << (width - 1), mask = width == 32 ? 0xFFFFFFFFu : ((1u << width) - 1), reg = mask;
    for (long i = 0; i < n; i++) {
        int fb = ((reg & top) ? 1 : 0) ^ (bits[i] & 1);
        reg = (reg << 1) & mask;
        if (fb) reg ^= poly;
    }
    return (reg ^ mask) & mask;
}

/* ------------------------------------------------------------------ */
/* Polar codes, natural order: x = u F^{(x)n}, F = [[1,0],[1,1]]. */

static double ga_phi(double x) {
    if (x <= 0) return 1.0;
    if (x < 10) return exp(-0.4527 * pow(x, 0.86) + 0.0218);
    return sqrt(M_PI / x) * exp(-x / 4) * (1 - 10 / (7 * x));
}

static double ga_phi_inv(double y) {
    if (y >= 1.0) return 0.0;
    if (y <= 0) return 1e6;
    if (y > 0.0385) {
        double v = (0.0218 - log(y)) / 0.4527;
        return pow(v, 1 / 0.86);
    }
    /* Newton in log domain on the asymptotic form */
    double x = 10;
    double ly = log(y);
    for (int i = 0; i < 40; i++) {
        double f = 0.5 * log(M_PI / x) - x / 4 + log(1 - 10 / (7 * x)) - ly;
        double df = -0.5 / x - 0.25 + (10.0 / (7 * x * x)) / (1 - 10 / (7 * x));
        double nx = x - f / df;
        if (nx < 10) nx = 10;
        if (fabs(nx - x) < 1e-9 * x) {
            x = nx;
            break;
        }
        x = nx;
        if (x > 1e6) return 1e6;
    }
    return x;
}

static void ga_rec(double *m, int size, double *leaf, int *li) {
    if (size == 1) {
        leaf[(*li)++] = m[0];
        return;
    }
    int h = size / 2;
    double *c = malloc(sizeof(double) * h);
    for (int j = 0; j < h; j++) {
        double a = m[j], b = m[j + h];
        if (a >= 1e5)
            c[j] = b;
        else if (b >= 1e5)
            c[j] = a;
        else
            c[j] = ga_phi_inv(1 - (1 - ga_phi(a)) * (1 - ga_phi(b)));
    }
    ga_rec(c, h, leaf, li);
    for (int j = 0; j < h; j++) {
        double v = m[j] + m[j + h];
        c[j] = v > 1e6 ? 1e6 : v;
    }
    ga_rec(c, h, leaf, li);
    free(c);
}

typedef struct {
    double v;
    int i;
} VI;

static int vi_cmp(const void *a, const void *b) {
    const VI *x = a, *y = b;
    if (x->v > y->v) return -1;
    if (x->v < y->v) return 1;
    return x->i - y->i;
}

/* Leaf LLR means for a rate-matched code at design Es/N0 (dB, BPSK-equivalent).
 * mode 0: shortening (last N-E coded bits known zero); mode 1: puncturing (first N-E). */
static void ga_leaves(int N, int E, int mode, double snr_db, double *leaf) {
    double *m = malloc(sizeof(double) * N);
    double mean = 4.0 * pow(10.0, snr_db / 10.0);
    for (int i = 0; i < N; i++) {
        if (mode == 0)
            m[i] = i < E ? mean : 1e6;
        else
            m[i] = i < N - E ? 0.0 : mean;
    }
    int li = 0;
    ga_rec(m, N, leaf, &li);
    free(m);
}

static double qfunc(double x) { return 0.5 * erfc(x / sqrt(2.0)); }

/* Choose K information positions; returns estimated block error (union bound). */
static double select_info(int N, int E, int K, int mode, const double *leaf, uint8_t *frozen) {
    VI *v = malloc(sizeof(VI) * N);
    int cnt = 0;
    for (int i = 0; i < N; i++) {
        frozen[i] = 1;
        int prefrozen = mode == 0 ? (i >= E) : (i < N - E);
        if (!prefrozen) {
            /* quantize so the ranking is robust to last-bit float differences */
            v[cnt].v = floor(leaf[i] * 1e6) / 1e6;
            v[cnt].i = i;
            cnt++;
        }
    }
    qsort(v, cnt, sizeof(VI), vi_cmp);
    double bler = 0;
    for (int k = 0; k < K && k < cnt; k++) {
        frozen[v[k].i] = 0;
        bler += qfunc(sqrt(v[k].v / 2));
    }
    free(v);
    return bler;
}

/* Construct a code; picks the design SNR where the union bound reaches `target`.
 * Returns the design SNR (dB). */
EXPORT double polar_construct(int N, int E, int K, int mode, double target, uint8_t *frozen) {
    double *leaf = malloc(sizeof(double) * N);
    double lo = -30, hi = 40;
    for (int it = 0; it < 40; it++) {
        double mid = 0.5 * (lo + hi);
        ga_leaves(N, E, mode, mid, leaf);
        double b = select_info(N, E, K, mode, leaf, frozen);
        if (b > target)
            lo = mid;
        else
            hi = mid;
        if (hi - lo < 0.01) break;
    }
    ga_leaves(N, E, mode, hi, leaf);
    select_info(N, E, K, mode, leaf, frozen);
    free(leaf);
    return hi;
}

EXPORT void polar_encode(int N, const uint8_t *frozen, const uint8_t *info, uint8_t *x) {
    int k = 0;
    for (int i = 0; i < N; i++) x[i] = frozen[i] ? 0 : (info[k++] & 1);
    for (int len = 1; len < N; len <<= 1)
        for (int i = 0; i < N; i += 2 * len)
            for (int j = i; j < i + len; j++) x[j] ^= x[j + len];
}

/* ---------- SCL decoder with copy-on-write stage arrays ---------- */

typedef struct {
    int N, n, L;
    float **apool;   /* [s][L * 2^s] */
    uint8_t **bpool; /* [s][L * 2^s] */
    int **aref, **bref;
    int **aidx, **bidx; /* [s][path] */
    int **afree, **bfree, *nafree, *nbfree;
    double *pm;
    int *active, nactive_unused;
    int *freepaths, nfreepaths;
    const float *chan;
    const uint8_t *frozen;
    int K, infocount;
    uint8_t *hbit; /* [K][L] */
    uint8_t *hpar; /* [K][L] parent slot */
} SCL;

static float *a_read(SCL *d, int s, int p) {
    if (s == d->n) return (float *)d->chan;
    return d->apool[s] + ((size_t)d->aidx[s][p] << s);
}

static float *a_write(SCL *d, int s, int p) {
    int i = d->aidx[s][p];
    if (d->aref[s][i] > 1) {
        d->aref[s][i]--;
        i = d->afree[s][--d->nafree[s]];
        d->aref[s][i] = 1;
        d->aidx[s][p] = i;
    }
    return d->apool[s] + ((size_t)i << s);
}

static uint8_t *b_read(SCL *d, int s, int p) { return d->bpool[s] + ((size_t)d->bidx[s][p] << s); }

static uint8_t *b_write(SCL *d, int s, int p, int keep) {
    int i = d->bidx[s][p];
    if (d->bref[s][i] > 1) {
        int j = d->bfree[s][--d->nbfree[s]];
        if (keep) memcpy(d->bpool[s] + ((size_t)j << s), d->bpool[s] + ((size_t)i << s), (size_t)1 << s);
        d->bref[s][i]--;
        d->bref[s][j] = 1;
        d->bidx[s][p] = j;
        i = j;
    }
    return d->bpool[s] + ((size_t)i << s);
}

static void path_kill(SCL *d, int p) {
    d->active[p] = 0;
    d->freepaths[d->nfreepaths++] = p;
    for (int s = 0; s < d->n; s++) {
        int i = d->aidx[s][p];
        if (--d->aref[s][i] == 0) d->afree[s][d->nafree[s]++] = i;
    }
    for (int s = 0; s <= d->n; s++) {
        int i = d->bidx[s][p];
        if (--d->bref[s][i] == 0) d->bfree[s][d->nbfree[s]++] = i;
    }
}

static int path_clone(SCL *d, int p) {
    int q = d->freepaths[--d->nfreepaths];
    d->active[q] = 1;
    for (int s = 0; s < d->n; s++) {
        d->aidx[s][q] = d->aidx[s][p];
        d->aref[s][d->aidx[s][p]]++;
    }
    for (int s = 0; s <= d->n; s++) {
        d->bidx[s][q] = d->bidx[s][p];
        d->bref[s][d->bidx[s][p]]++;
    }
    d->pm[q] = d->pm[p];
    return q;
}

static inline float fmin_sum(float a, float b) {
    float aa = fabsf(a), bb = fabsf(b);
    float m = aa < bb ? aa : bb;
    return ((a < 0) ^ (b < 0)) ? -m : m;
}

typedef struct {
    double m;
    int p, u;
} Cand;

static int cand_cmp(const void *a, const void *b) {
    const Cand *x = a, *y = b;
    if (x->m < y->m) return -1;
    if (x->m > y->m) return 1;
    if (x->p != y->p) return x->p - y->p;
    return x->u - y->u;
}

static void scl_leaf(SCL *d, int phi) {
    int L = d->L;
    if (d->frozen[phi]) {
        for (int p = 0; p < L; p++) {
            if (!d->active[p]) continue;
            float llr = a_read(d, 0, p)[0];
            if (llr < 0) d->pm[p] -= llr;
            b_write(d, 0, p, 0)[0] = 0;
        }
        return;
    }
    Cand c[2 * 64];
    int nc = 0;
    for (int p = 0; p < L; p++) {
        if (!d->active[p]) continue;
        float llr = a_read(d, 0, p)[0];
        c[nc].p = p;
        c[nc].u = 0;
        c[nc].m = d->pm[p] + (llr < 0 ? -llr : 0);
        nc++;
        c[nc].p = p;
        c[nc].u = 1;
        c[nc].m = d->pm[p] + (llr > 0 ? llr : 0);
        nc++;
    }
    qsort(c, nc, sizeof(Cand), cand_cmp);
    int keep = nc < L ? nc : L;
    int k0[64] = {0}, k1[64] = {0};
    double m0[64], m1[64];
    for (int i = 0; i < keep; i++) {
        if (c[i].u)
            k1[c[i].p] = 1, m1[c[i].p] = c[i].m;
        else
            k0[c[i].p] = 1, m0[c[i].p] = c[i].m;
    }
    int idx = d->infocount;
    /* kill first, so clones always find free slots */
    for (int p = 0; p < L; p++)
        if (d->active[p] && !k0[p] && !k1[p]) path_kill(d, p);
    int act[64];
    for (int p = 0; p < L; p++) act[p] = d->active[p];
    for (int p = 0; p < L; p++) {
        if (!act[p]) continue;
        if (k0[p] && k1[p]) {
            int q = path_clone(d, p);
            d->pm[p] = m0[p];
            d->pm[q] = m1[p];
            b_write(d, 0, p, 0)[0] = 0;
            b_write(d, 0, q, 0)[0] = 1;
            d->hbit[idx * L + p] = 0;
            d->hpar[idx * L + p] = (uint8_t)p;
            d->hbit[idx * L + q] = 1;
            d->hpar[idx * L + q] = (uint8_t)p;
        } else {
            int u = k1[p];
            d->pm[p] = u ? m1[p] : m0[p];
            b_write(d, 0, p, 0)[0] = (uint8_t)u;
            d->hbit[idx * L + p] = (uint8_t)u;
            d->hpar[idx * L + p] = (uint8_t)p;
        }
    }
    d->infocount++;
}

static void scl_node(SCL *d, int s, int phi0) {
    if (s == 0) {
        scl_leaf(d, phi0);
        return;
    }
    int h = 1 << (s - 1), L = d->L;
    for (int p = 0; p < L; p++) {
        if (!d->active[p]) continue;
        float *a = a_read(d, s, p);
        float *o = a_write(d, s - 1, p);
        for (int j = 0; j < h; j++) o[j] = fmin_sum(a[j], a[j + h]);
    }
    scl_node(d, s - 1, phi0);
    for (int p = 0; p < L; p++) {
        if (!d->active[p]) continue;
        uint8_t *bl = b_read(d, s - 1, p);
        uint8_t *b = b_write(d, s, p, 0);
        memcpy(b, bl, (size_t)h);
    }
    for (int p = 0; p < L; p++) {
        if (!d->active[p]) continue;
        float *a = a_read(d, s, p);
        uint8_t *bl = b_read(d, s, p);
        float *o = a_write(d, s - 1, p);
        for (int j = 0; j < h; j++) o[j] = a[j + h] + (bl[j] ? -a[j] : a[j]);
    }
    scl_node(d, s - 1, phi0 + h);
    if (s < d->n) {
        for (int p = 0; p < L; p++) {
            if (!d->active[p]) continue;
            uint8_t *r = b_read(d, s - 1, p);
            uint8_t *b = b_write(d, s, p, 1);
            for (int j = 0; j < h; j++) {
                b[j] ^= r[j];
                b[j + h] = r[j];
            }
        }
    }
}

typedef struct {
    double m;
    int p;
} PM;

static int pm_cmp(const void *a, const void *b) {
    const PM *x = a, *y = b;
    if (x->m < y->m) return -1;
    if (x->m > y->m) return 1;
    return x->p - y->p;
}

/* llr: N natural-order LLRs, log P(x=0)/P(x=1). info_out: K bits of the selected path.
 * CRC: the first crc_width info bits must equal the CRC of the remaining K - crc_width.
 * Returns 1 if a CRC-valid path was found (crc_width 0: always 1). */
EXPORT int polar_decode(int N, const uint8_t *frozen, const float *llr, int K, int L, uint32_t crc_poly, int crc_width,
                        uint8_t *info_out) {
    if (L > 64) L = 64;
    if (L < 1) L = 1;
    SCL d;
    memset(&d, 0, sizeof(d));
    int n = 0;
    while ((1 << n) < N) n++;
    d.N = N;
    d.n = n;
    d.L = L;
    d.chan = llr;
    d.frozen = frozen;
    d.K = K;
    d.apool = malloc(sizeof(float *) * (n + 1));
    d.bpool = malloc(sizeof(uint8_t *) * (n + 1));
    d.aref = malloc(sizeof(int *) * (n + 1));
    d.bref = malloc(sizeof(int *) * (n + 1));
    d.aidx = malloc(sizeof(int *) * (n + 1));
    d.bidx = malloc(sizeof(int *) * (n + 1));
    d.afree = malloc(sizeof(int *) * (n + 1));
    d.bfree = malloc(sizeof(int *) * (n + 1));
    d.nafree = calloc(n + 1, sizeof(int));
    d.nbfree = calloc(n + 1, sizeof(int));
    for (int s = 0; s <= n; s++) {
        d.apool[s] = malloc(sizeof(float) * ((size_t)L << s));
        d.bpool[s] = calloc((size_t)L << s, 1);
        d.aref[s] = calloc(L, sizeof(int));
        d.bref[s] = calloc(L, sizeof(int));
        d.aidx[s] = calloc(L, sizeof(int));
        d.bidx[s] = calloc(L, sizeof(int));
        d.afree[s] = malloc(sizeof(int) * L);
        d.bfree[s] = malloc(sizeof(int) * L);
        /* path 0 owns array 0; the rest are free */
        d.aref[s][0] = 1;
        d.bref[s][0] = 1;
        for (int i = L - 1; i >= 1; i--) {
            d.afree[s][d.nafree[s]++] = i;
            d.bfree[s][d.nbfree[s]++] = i;
        }
    }
    d.pm = calloc(L, sizeof(double));
    d.active = calloc(L, sizeof(int));
    d.freepaths = malloc(sizeof(int) * L);
    d.active[0] = 1;
    for (int p = L - 1; p >= 1; p--) d.freepaths[d.nfreepaths++] = p;
    d.hbit = calloc((size_t)(K > 0 ? K : 1) * L, 1);
    d.hpar = calloc((size_t)(K > 0 ? K : 1) * L, 1);

    if (n == 0) {
        /* trivial N=1 */
    }
    scl_node(&d, n, 0);

    PM order[64];
    int no = 0;
    for (int p = 0; p < L; p++)
        if (d.active[p]) order[no].m = d.pm[p], order[no].p = p, no++;
    qsort(order, no, sizeof(PM), pm_cmp);
    uint8_t *u = malloc((size_t)(K > 0 ? K : 1));
    int ok = 0;
    for (int r = 0; r < no; r++) {
        int slot = order[r].p;
        for (int i = K - 1; i >= 0; i--) {
            u[i] = d.hbit[i * L + slot];
            slot = d.hpar[i * L + slot];
        }
        int pass = 1;
        if (crc_width > 0) {
            uint32_t want = 0;
            for (int i = 0; i < crc_width; i++) want = (want << 1) | u[i];
            pass = crc_bits(u + crc_width, K - crc_width, crc_poly, crc_width) == want;
        }
        if (pass || r == 0) memcpy(info_out, u, (size_t)K);
        if (pass) {
            ok = 1;
            break;
        }
    }
    free(u);
    for (int s = 0; s <= n; s++) {
        free(d.apool[s]);
        free(d.bpool[s]);
        free(d.aref[s]);
        free(d.bref[s]);
        free(d.aidx[s]);
        free(d.bidx[s]);
        free(d.afree[s]);
        free(d.bfree[s]);
    }
    free(d.apool);
    free(d.bpool);
    free(d.aref);
    free(d.bref);
    free(d.aidx);
    free(d.bidx);
    free(d.afree);
    free(d.bfree);
    free(d.nafree);
    free(d.nbfree);
    free(d.pm);
    free(d.active);
    free(d.freepaths);
    free(d.hbit);
    free(d.hpar);
    return ok;
}

/* ------------------------------------------------------------------ */
/* Transform-coefficient entropy coder (audio MDCT, image residuals).
 * Context-adaptive binary arithmetic coding of quantized integers with a
 * learned prior (one byte per context) and two-rate probability estimators. */

typedef struct {
    uint16_t a, b;
} P2;

static inline int p2get(const P2 *p) {
    int v = ((int)p->a + (int)p->b) >> 1;
    return v < 64 ? 64 : (v > 65472 ? 65472 : v);
}

static inline void p2upd(P2 *p, int y) {
    if (y) {
        p->a += (uint16_t)((65535 - p->a) >> 4);
        p->b += (uint16_t)((65535 - p->b) >> 7);
    } else {
        p->a -= (uint16_t)(p->a >> 4);
        p->b -= (uint16_t)(p->b >> 7);
    }
}

#define TC_BANDS 11
#define TC_BUCKETS 9
#define TC_MAGS 8
#define TC_ZERO_CTX (TC_BANDS * TC_BUCKETS)
#define TC_NCTX (TC_ZERO_CTX + 4 * TC_BUCKETS * TC_MAGS)

static int tc_band(int k, int M) {
    /* bands relative to a 256-bin frame */
    int kk = (int)((long)k * 256 / M);
    static const int edges[TC_BANDS - 1] = {2, 4, 8, 16, 32, 48, 64, 96, 128, 192};
    int b = 0;
    while (b < TC_BANDS - 1 && kk >= edges[b]) b++;
    return b;
}

static int tc_bucket(int s) {
    static const int lim[TC_BUCKETS - 1] = {0, 1, 2, 3, 5, 8, 12, 20};
    int b = 0;
    while (b < TC_BUCKETS - 1 && s > lim[b]) b++;
    return b;
}

static inline int iabs4(int v) {
    v = v < 0 ? -v : v;
    return v > 4 ? 4 : v;
}

typedef struct {
    int mode; /* 0 encode, 1 decode, 2 count */
    Coder c;
    P2 *p;
    uint32_t *counts;
} TC;

static int tc_bit(TC *t, int ctx, int y) {
    if (t->mode == 2) {
        t->counts[2 * ctx + y]++;
        return y;
    }
    int p = p2get(&t->p[ctx]);
    if (t->mode == 0)
        enc_bit(&t->c, y, p);
    else
        y = dec_bit(&t->c, p);
    p2upd(&t->p[ctx], y);
    return y;
}

static int tc_bypass(TC *t, int y) {
    if (t->mode == 2) return y;
    if (t->mode == 0)
        enc_bit(&t->c, y, 32768);
    else
        y = dec_bit(&t->c, 32768);
    return y;
}

/* q: T x M row-major. Returns bits written (encode), 0 (decode/count), or -1 on error. */
EXPORT long tc_code(int mode, int32_t *q, int T, int M, const uint8_t *prior, uint8_t *buf, long cap_bits,
                    uint32_t *counts) {
    init_tables();
    TC t;
    t.mode = mode;
    t.counts = counts;
    t.p = malloc(sizeof(P2) * TC_NCTX);
    for (int i = 0; i < TC_NCTX; i++) {
        int v = squash(((int)prior[i] - 128) * 16) * 16;
        if (v < 64) v = 64;
        t.p[i].a = t.p[i].b = (uint16_t)v;
    }
    if (mode == 0) enc_init(&t.c, buf, cap_bits);
    if (mode == 1) dec_init(&t.c, buf, cap_bits);
    long err = 0;
    for (int f = 0; f < T && !err; f++) {
        int32_t *row = q + (long)f * M, *prev = f ? q + (long)(f - 1) * M : NULL;
        for (int k = 0; k < M; k++) {
            int s = 2 * (k > 0 ? iabs4(row[k - 1]) : 0) + (k > 1 ? iabs4(row[k - 2]) : 0);
            if (prev) s += 2 * iabs4(prev[k]) + (k > 0 ? iabs4(prev[k - 1]) : 0) + (k + 1 < M ? iabs4(prev[k + 1]) : 0);
            int bk = tc_bucket(s), band = tc_band(k, M);
            int v = mode == 1 ? 0 : row[k];
            int a = v < 0 ? -v : v;
            int nz = tc_bit(&t, band * TC_BUCKETS + bk, a != 0);
            if (!nz) {
                row[k] = 0;
                continue;
            }
            int neg = tc_bypass(&t, v < 0);
            int mag = 1, base = TC_ZERO_CTX + ((band < 8 ? band / 2 : 3) * TC_BUCKETS + bk) * TC_MAGS;
            int i = 0;
            while (1) {
                int more = tc_bit(&t, base + (i < TC_MAGS ? i : TC_MAGS - 1), mode == 1 ? 0 : (a > mag));
                if (!more) break;
                mag++;
                i++;
                if (i == 15) {
                    /* Exp-Golomb (order 0) escape for the remainder */
                    int r = a - mag, nb = 0;
                    if (mode != 1) {
                        int x = r + 1;
                        while ((x >> (nb + 1)) > 0) nb++;
                        for (int j = 0; j < nb; j++) tc_bypass(&t, 1);
                        tc_bypass(&t, 0);
                        for (int j = nb - 1; j >= 0; j--) tc_bypass(&t, (x >> j) & 1);
                    } else {
                        while (tc_bypass(&t, 0)) {
                            if (++nb > 30) {
                                err = 1;
                                break;
                            }
                        }
                        int x = 1;
                        for (int j = 0; j < nb && !err; j++) x = (x << 1) | tc_bypass(&t, 0);
                        r = x - 1;
                    }
                    mag += r;
                    break;
                }
            }
            row[k] = neg ? -mag : mag;
        }
    }
    long out = 0;
    if (mode == 0) {
        enc_flush(&t.c);
        out = t.c.overflow ? -1 : t.c.pos;
    }
    free(t.p);
    return err ? -1 : out;
}

EXPORT int tc_contexts(void) { return TC_NCTX; }
