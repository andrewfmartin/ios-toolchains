#include <lzma.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static const uint8_t input[] = {0, 0, 0, 1, 2, 255, 0, 0, 0, 3};
static int raw(lzma_vli id) {
    lzma_options_lzma opt;
    if (lzma_lzma_preset(&opt, 1)) return 1;
    opt.dict_size = 1u << 20;
    lzma_filter filters[] = {{id, &opt}, {LZMA_VLI_UNKNOWN, NULL}};
    uint8_t compressed[1024], decoded[1024];
    size_t c = 0, i = 0, o = 0;
    if (lzma_raw_buffer_encode(filters, NULL, input, sizeof(input), compressed, &c, sizeof(compressed)) != LZMA_OK) return 2;
    if (lzma_raw_buffer_decode(filters, NULL, compressed, &i, c, decoded, &o, sizeof(decoded)) != LZMA_OK) return 3;
    return !(i == c && o == sizeof(input) && memcmp(input, decoded, o) == 0);
}
int main(void) {
    if (raw(LZMA_FILTER_LZMA1) || raw(LZMA_FILTER_LZMA2)) return 1;
    uint8_t compressed[1024], decoded[1024];
    size_t c = 0, i = 0, o = 0;
    uint64_t limit = 64u * 1024u * 1024u;
    if (lzma_easy_buffer_encode(1, LZMA_CHECK_CRC64, NULL, input, sizeof(input), compressed, &c, sizeof(compressed)) != LZMA_OK) return 2;
    if (lzma_stream_buffer_decode(&limit, 0, NULL, compressed, &i, c, decoded, &o, sizeof(decoded)) != LZMA_OK) return 3;
    if (i != c || o != sizeof(input) || memcmp(input, decoded, o)) return 4;
    printf("liblzma %s: raw LZMA1, raw LZMA2, XZ passed\n", lzma_version_string());
    return 0;
}
