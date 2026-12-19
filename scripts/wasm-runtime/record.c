#include <stdint.h>
#include <stddef.h>

// Keep the exchange region outside the runtime allocator on both widths.
struct exchange { int8_t text[11]; int32_t value; };
_Static_assert(offsetof(struct exchange,value) == 12, "record alignment");
static struct exchange record;
struct exchange *record_address(void) { return &record; }

#ifdef __wasm32__
// A 64-bit compiler length must never silently wrap to the size of our record.
extern void *_FortranAioBeginInternalFormattedOutput(
    char *, uint64_t, const char *, uint64_t, const void *, void **, uint64_t,
    const char *, int);
void oversized_record(void) {
    _FortranAioBeginInternalFormattedOutput((char *)record.text, (UINT64_C(1) << 32) + 11,
                                            "(i11)", 5, NULL, NULL, 0, NULL, 0);
}
#endif
