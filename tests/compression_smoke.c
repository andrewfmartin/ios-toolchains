#include <archive.h>
#include <archive_entry.h>
#include <lz4.h>
#include <lz4frame.h>
#include <zstd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "failed line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
static const char data[] = "\0\0\0\0raw binary payload\0\377\0";
static void roundtrip(int format, int filter) {
    char buffer[65536], out[sizeof(data)];
    size_t used=0, pos=0;
    struct archive *w=archive_write_new();
    CHECK(w);
    CHECK(archive_write_set_format(w,format)==ARCHIVE_OK);
    CHECK(archive_write_add_filter(w,filter)==ARCHIVE_OK);
    CHECK(archive_write_open_memory(w,buffer,sizeof(buffer),&used)==ARCHIVE_OK);
    struct archive_entry *e=archive_entry_new();
    CHECK(e);
    archive_entry_set_pathname(e,"fixture.bin");
    archive_entry_set_filetype(e,AE_IFREG);
    archive_entry_set_perm(e,0644);
    archive_entry_set_size(e,sizeof(data));
    CHECK(archive_write_header(w,e)==ARCHIVE_OK);
    CHECK(archive_write_data(w,data,sizeof(data))==(la_ssize_t)sizeof(data));
    archive_entry_free(e);
    CHECK(archive_write_close(w)==ARCHIVE_OK);
    CHECK(archive_write_free(w)==ARCHIVE_OK);
    struct archive *r=archive_read_new();
    CHECK(r);
    CHECK(archive_read_support_format_all(r)==ARCHIVE_OK);
    /* Register only the required native filter, never a program filter. */
    CHECK(archive_read_support_filter_by_code(r,filter)==ARCHIVE_OK);
    CHECK(archive_read_open_memory(r,buffer,used)==ARCHIVE_OK);
    CHECK(archive_read_next_header(r,&e)==ARCHIVE_OK);
    CHECK(strcmp(archive_entry_pathname(e),"fixture.bin")==0);
    while(pos<sizeof(out)) {
        la_ssize_t n=archive_read_data(r,out+pos,sizeof(out)-pos);
        CHECK(n>0); pos+=(size_t)n;
    }
    CHECK(memcmp(data,out,sizeof(data))==0);
    char extra;
    CHECK(archive_read_data(r,&extra,1)==0);
    CHECK(archive_read_next_header(r,&e)==ARCHIVE_EOF);
    CHECK(archive_read_free(r)==ARCHIVE_OK);
    printf("archive format %d filter %d: passed\n",format,filter);
}
int main(void) {
    char c[1024], o[sizeof(data)];
    size_t n=ZSTD_compress(c,sizeof(c),data,sizeof(data),3);
    CHECK(!ZSTD_isError(n));
    CHECK(ZSTD_decompress(o,sizeof(o),c,n)==sizeof(data));
    CHECK(memcmp(data,o,sizeof(data))==0);
    int m=LZ4_compress_default(data,c,(int)sizeof(data),(int)sizeof(c));
    CHECK(m>0);
    CHECK(LZ4_decompress_safe(c,o,m,(int)sizeof(o))==sizeof(data));
    CHECK(memcmp(data,o,sizeof(data))==0);
    roundtrip(ARCHIVE_FORMAT_TAR_USTAR,ARCHIVE_FILTER_NONE);
    roundtrip(ARCHIVE_FORMAT_TAR_USTAR,ARCHIVE_FILTER_GZIP);
    roundtrip(ARCHIVE_FORMAT_TAR_USTAR,ARCHIVE_FILTER_BZIP2);
    roundtrip(ARCHIVE_FORMAT_TAR_USTAR,ARCHIVE_FILTER_XZ);
    roundtrip(ARCHIVE_FORMAT_TAR_USTAR,ARCHIVE_FILTER_LZ4);
    roundtrip(ARCHIVE_FORMAT_TAR_USTAR,ARCHIVE_FILTER_ZSTD);
    roundtrip(ARCHIVE_FORMAT_ZIP,ARCHIVE_FILTER_NONE);
    roundtrip(ARCHIVE_FORMAT_7ZIP,ARCHIVE_FILTER_NONE);
    printf("native compression smoke tests passed\n");
    return 0;
}
