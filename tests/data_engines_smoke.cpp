#include <simdjson.h>
#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>
#include <libdeflate.h>
#include <nanoarrow/nanoarrow.h>
#include <xxhash.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"failed %d: %s\n",__LINE__,#x); std::exit(1); } } while(0)
int main() {
  simdjson::dom::parser parser;
  simdjson::padded_string json("{\"n\":42}",8);
  int64_t n=0;
  CHECK(!parser.parse(json)["n"].get(n) && n==42);
  int error; PCRE2_SIZE offset;
  auto *re=pcre2_compile((PCRE2_SPTR)"^[0-9]+$",PCRE2_ZERO_TERMINATED,0,&error,&offset,nullptr);
  CHECK(re);
  auto *match=pcre2_match_data_create_from_pattern(re,nullptr);
  CHECK(match && pcre2_match(re,(PCRE2_SPTR)"123",3,0,0,match,nullptr)==1);
  pcre2_match_data_free(match); pcre2_code_free(re);
  CHECK(XXH64("",0,0)==0xef46db3751d8e999ULL);
  const char data[]="sample\0binary"; char compressed[256], decoded[sizeof(data)]; size_t out=0;
  auto *c=libdeflate_alloc_compressor(3); auto *d=libdeflate_alloc_decompressor();
  CHECK(c && d);
  size_t size=libdeflate_gzip_compress(c,data,sizeof(data),compressed,sizeof(compressed));
  CHECK(size && libdeflate_gzip_decompress(d,compressed,size,decoded,sizeof(decoded),&out)==LIBDEFLATE_SUCCESS);
  CHECK(out==sizeof(data) && !memcmp(data,decoded,out));
  libdeflate_free_compressor(c); libdeflate_free_decompressor(d);
  ArrowArray arr; CHECK(ArrowArrayInitFromType(&arr,NANOARROW_TYPE_INT64)==NANOARROW_OK);
  CHECK(ArrowArrayStartAppending(&arr)==NANOARROW_OK);
  CHECK(ArrowArrayAppendInt(&arr,42)==NANOARROW_OK);
  CHECK(ArrowArrayFinishBuildingDefault(&arr,nullptr)==NANOARROW_OK && arr.length==1);
  arr.release(&arr);
  std::puts("Five data-engine smoke checks passed.");
}
