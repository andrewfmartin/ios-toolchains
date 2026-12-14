#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
W="$PWD/.build/science"
D="$PWD/dist-science"
R="$PWD/science-report"
G="$1"
mkdir -p "$W/src" "$D" "$R"
exec > >(tee "$R/$G.log") 2>&1
export LC_ALL=C
fetch() {
  git clone --filter=blob:none --no-checkout "https://github.com/$2.git" "$W/src/$1"
  git -C "$W/src/$1" fetch --no-tags origin "$3"
  git -C "$W/src/$1" checkout --detach FETCH_HEAD
  test "$(git -C "$W/src/$1" rev-parse HEAD)" = "$3"
  printf '%s %s %s\n' "$1" "$2" "$3" >> "$R/revisions.txt"
}
sdk() { if [ "$1" = host ]; then echo macosx; else echo "$1"; fi; }
build() {
  local n="$1" s="$2" src="$3"; shift 3
  local root target
  root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
  local -a args=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 "-DCMAKE_OSX_SYSROOT=$root" "-DCMAKE_INSTALL_PREFIX=$W/$s/$n" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON)
  export PKG_CONFIG_PATH="" PKG_CONFIG_LIBDIR="$W/empty"
  mkdir -p "$PKG_CONFIG_LIBDIR"
  if [ "$s" != host ]; then
    args+=(-DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 "-DCMAKE_FIND_ROOT_PATH=$root;$W/$s" -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER)
  fi
  cmake -S "$src" -B "$W/$s/$n-build" "${args[@]}" "$@"
  cmake --build "$W/$s/$n-build" --parallel 4
  cmake --install "$W/$s/$n-build"
}
check() {
  local s="$1" lang="$2" n="$3" src="$4"; shift 4
  local target root
  case "$s" in host) target=arm64-apple-macos;; iphoneos) target=arm64-apple-ios16.0;; iphonesimulator) target=arm64-apple-ios16.0-simulator;; esac
  root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
  xcrun --sdk "$(sdk "$s")" "$lang" -target "$target" -isysroot "$root" "$src" "$@" -o "$W/$s/$n-smoke"
  xcrun lipo "$W/$s/$n-smoke" -verify_arch arm64
  if [ "$s" = host ]; then (cd "$W/$s" && "./$n-smoke"); else
    xcrun vtool -show-build "$W/$s/$n-smoke" | tee "$R/$s-$n.txt"
    if [ "$s" = iphoneos ]; then grep -E 'platform[[:space:]]+IOS$' "$R/$s-$n.txt"; else grep -E 'platform[[:space:]]+IOSSIMULATOR$' "$R/$s-$n.txt"; fi
  fi
}
preserve() {
  local n="$1" scope="$2" d="$D/$1"
  mkdir -p "$d/licenses"
  for s in iphoneos iphonesimulator; do
    mkdir -p "$d/$s"
    cp -R "$W/$s/$n/." "$d/$s/"
    count=0
    while IFS= read -r a; do xcrun lipo "$a" -verify_arch arm64; count=$((count+1)); done < <(find "$d/$s/lib" -name '*.a' -type f)
    test "$count" -gt 0
  done
  find "$W/src/$n" -maxdepth 1 -type f \( -iname 'license*' -o -iname 'copying*' -o -iname 'notice*' -o -iname 'copyright*' \) -exec cp {} "$d/licenses/" \;
  # Some packages keep their licenses under docs.
  if [ -z "$(find "$d/licenses" -type f -print -quit)" ]; then
    find "$W/src/$n" -maxdepth 3 -type f \( -iname 'license*' -o -iname 'copying*' -o -iname 'notice*' -o -iname 'copyright*' -o -name 'FTL.TXT' -o -name 'GPLv2.TXT' \) -exec cp {} "$d/licenses/" \;
  fi
  test -n "$(find "$d/licenses" -type f -print -quit)"
  cp "$R/revisions.txt" "$d/"
  printf '%s\nHost smoke passed. ARM64 device and simulator fixture cross-linked. No iOS execution or private app integration. Review redistribution notices and transitive dependencies before distribution.\n' "$scope" > "$d/VALIDATION.txt"
  (cd "$d" && find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS)
}
geometry() {
  fetch geos libgeos/geos 431568d6e311e0bbfb057b4ec3d44d0d3ba3335f
  cat > "$W/geos.c" <<'EOF'
#include <geos_c.h>
#include <math.h>
int main(void){GEOSContextHandle_t c=GEOS_init_r();GEOSWKTReader*r=GEOSWKTReader_create_r(c);GEOSGeometry*g=GEOSWKTReader_read_r(c,r,"POLYGON ((0 0, 2 0, 2 2, 0 2, 0 0))");double a=0;int ok=g&&GEOSArea_r(c,g,&a)&&fabs(a-4)<1e-9;if(g)GEOSGeom_destroy_r(c,g);GEOSWKTReader_destroy_r(c,r);GEOS_finish_r(c);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    build geos "$s" "$W/src/geos" -DBUILD_DOCUMENTATION=OFF -DBUILD_BENCHMARKS=OFF -DCMAKE_CXX_FLAGS=-Wno-error=deprecated-literal-operator
    p="$W/$s/geos"
    check "$s" clang++ geos "$W/geos.c" -I"$p/include" "$p/lib/libgeos_c.a" "$p/lib/libgeos.a"
  done
  preserve geos "GEOS 3.13.1 geometry area fixture"
}
projection() {
  fetch proj OSGeo/PROJ 7c3d4a1fa9c1d5a3941b5eaee7c8d149f5936f54
  cat > "$W/proj.c" <<'EOF'
#include <proj.h>
#include <math.h>
int main(void){PJ_CONTEXT*c=proj_context_create();const char*paths[]={"proj/share/proj"};proj_context_set_search_paths(c,1,paths);PJ*p=proj_create_crs_to_crs(c,"EPSG:4326","EPSG:3857",0);if(!p)return 1;PJ_COORD a=proj_trans(p,PJ_FWD,proj_coord(0,0,0,0));int ok=isfinite(a.xy.x)&&isfinite(a.xy.y)&&fabs(a.xy.x)<0.01&&fabs(a.xy.y)<0.01;proj_destroy(p);proj_context_destroy(c);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
    build proj "$s" "$W/src/proj" -DBUILD_APPS=OFF -DENABLE_TIFF=OFF -DENABLE_CURL=OFF -DEMBED_PROJ_DATA_PATH=OFF -DEMBED_RESOURCE_FILES=OFF -DNLOHMANN_JSON_ORIGIN=internal -DEXE_SQLITE3=/usr/bin/sqlite3 "-DSQLite3_INCLUDE_DIR=$root/usr/include" "-DSQLite3_LIBRARY=$root/usr/lib/libsqlite3.tbd"
    p="$W/$s/proj"; test -s "$p/share/proj/proj.db"
    check "$s" clang++ proj "$W/proj.c" -I"$p/include" "$p/lib/libproj.a" -lsqlite3
  done
  preserve proj "PROJ 9.6.2 offline CRS transformation, bundled proj.db, system SQLite, no TIFF grids or network"
}
gdal() {
  geometry; projection
  fetch gdal OSGeo/gdal dde6141aeec6e3e823b8af9a930f9bb096bfbda2
  cat > "$W/gdal.c" <<'EOF'
#include <gdal.h>
#include <ogr_api.h>
int main(void){GDALAllRegister();GDALDriverH d=GDALGetDriverByName("GPKG");if(!d||!GDALGetDriverByName("GeoJSON"))return 1;GDALDatasetH ds=GDALCreate(d,"smoke.gpkg",0,0,0,GDT_Unknown,0);if(!ds)return 2;OGRLayerH l=GDALDatasetCreateLayer(ds,"fixture",0,wkbPoint,0);GDALClose(ds);if(!l)return 3;ds=GDALOpenEx("smoke.gpkg",GDAL_OF_VECTOR,0,0,0);if(!ds)return 4;int ok=GDALDatasetGetLayerCount(ds)==1;GDALClose(ds);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    p="$W/$s"; root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
    build gdal "$s" "$W/src/gdal" "-DCMAKE_PREFIX_PATH=$p/proj;$p/geos" -DGDAL_FIND_PACKAGE_PROJ_MODE=CONFIG -DGDAL_USE_EXTERNAL_LIBS=OFF -DGDAL_USE_INTERNAL_LIBS=WHEN_NO_EXTERNAL -DGDAL_USE_CURL=OFF -DGDAL_USE_SQLITE3=ON -DGDAL_USE_GEOS=ON -DGDAL_USE_LIBXML2=OFF -DGDAL_USE_OPENSSL=OFF -DGDAL_BUILD_OPTIONAL_DRIVERS=OFF -DOGR_BUILD_OPTIONAL_DRIVERS=OFF -DOGR_ENABLE_DRIVER_GPKG=ON -DOGR_ENABLE_DRIVER_SQLITE=ON -DOGR_ENABLE_DRIVER_GEOJSON=ON -DBUILD_APPS=OFF -DBUILD_PYTHON_BINDINGS=OFF -DBUILD_JAVA_BINDINGS=OFF -DBUILD_CSHARP_BINDINGS=OFF "-DSQLite3_INCLUDE_DIR=$root/usr/include" "-DSQLite3_LIBRARY=$root/usr/lib/libsqlite3.tbd"
    check "$s" clang++ gdal "$W/gdal.c" -I"$p/gdal/include" "$p/gdal/lib/libgdal.a" "$p/proj/lib/libproj.a" "$p/geos/lib/libgeos_c.a" "$p/geos/lib/libgeos.a" -lsqlite3 -lz -liconv
  done
  preserve gdal "GDAL 3.11.4 minimal offline GeoPackage and GeoJSON; needs matching GEOS and PROJ"
}
hdf() {
  fetch hdf5 HDFGroup/hdf5 7bf340440909d468dbb3cf41f0ea0d87f5050cea
  cat > "$W/hdf.c" <<'EOF'
#include <hdf5.h>
int main(void){hid_t f=H5Fcreate("smoke.h5",H5F_ACC_TRUNC,H5P_DEFAULT,H5P_DEFAULT);if(f<0)return 1;hsize_t n=3;int x[3]={1,2,3},y[3]={0};hid_t s=H5Screate_simple(1,&n,0);hid_t d=H5Dcreate2(f,"v",H5T_NATIVE_INT,s,H5P_DEFAULT,H5P_DEFAULT,H5P_DEFAULT);int ok=d>=0&&H5Dwrite(d,H5T_NATIVE_INT,H5S_ALL,H5S_ALL,H5P_DEFAULT,x)>=0&&H5Dread(d,H5T_NATIVE_INT,H5S_ALL,H5S_ALL,H5P_DEFAULT,y)>=0&&y[2]==3;if(d>=0)H5Dclose(d);H5Sclose(s);H5Fclose(f);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
    build hdf5 "$s" "$W/src/hdf5" -DBUILD_STATIC_LIBS=ON -DHDF5_BUILD_TOOLS=OFF -DHDF5_BUILD_UTILS=OFF -DHDF5_BUILD_EXAMPLES=OFF -DHDF5_BUILD_HL_LIB=ON -DHDF5_ENABLE_SZIP_SUPPORT=OFF -DHDF5_ENABLE_Z_LIB_SUPPORT=ON -DHDF5_ENABLE_PLUGIN_SUPPORT=OFF -DHDF5_ENABLE_ROS3_VFD=OFF -DHDF5_BUILD_CPP_LIB=OFF -DHDF5_BUILD_FORTRAN=OFF "-DZLIB_LIBRARY=$root/usr/lib/libz.tbd" "-DZLIB_INCLUDE_DIR=$root/usr/include"
    p="$W/$s/hdf5"; check "$s" clang hdf5 "$W/hdf.c" -I"$p/include" "$p/lib/libhdf5.a" -lz -lm
  done
  preserve hdf5 "HDF5 1.14.6 integer dataset round-trip; system zlib, no remote VFD"
  fetch netcdf Unidata/netcdf-c 3a6b1debf1557f07b606ce3653e44f0d711203be
  cat > "$W/nc.c" <<'EOF'
#include <netcdf.h>
int main(void){int f,d,v,x[2]={4,9},y[2]={0};if(nc_create("smoke.nc",NC_CLOBBER|NC_NETCDF4,&f))return 1;if(nc_def_dim(f,"n",2,&d)||nc_def_var(f,"v",NC_INT,1,&d,&v)||nc_enddef(f)||nc_put_var_int(f,v,x)||nc_close(f))return 2;if(nc_open("smoke.nc",NC_NOWRITE,&f)||nc_inq_varid(f,"v",&v)||nc_get_var_int(f,v,y)||nc_close(f))return 3;return y[0]!=4||y[1]!=9;}
EOF
  for s in host iphoneos iphonesimulator; do
    p="$W/$s"; root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
    build netcdf "$s" "$W/src/netcdf" "-DCMAKE_PREFIX_PATH=$p/hdf5" -DNETCDF_ENABLE_NETCDF4=ON -DNETCDF_ENABLE_HDF5=ON -DNETCDF_ENABLE_REMOTE_FUNCTIONALITY=OFF -DNETCDF_ENABLE_NCZARR=OFF -DNETCDF_ENABLE_PLUGINS=OFF -DNETCDF_ENABLE_FILTER_SZIP=OFF -DNETCDF_ENABLE_FILTER_BZ2=OFF -DNETCDF_ENABLE_FILTER_BLOSC=OFF -DNETCDF_ENABLE_FILTER_ZSTD=OFF -DNETCDF_BUILD_UTILITIES=OFF -DNETCDF_ENABLE_TESTS=OFF -DNETCDF_ENABLE_EXAMPLES=OFF "-DZLIB_LIBRARY=$root/usr/lib/libz.tbd" "-DZLIB_INCLUDE_DIR=$root/usr/include"
    check "$s" clang netcdf "$W/nc.c" -I"$p/netcdf/include" "$p/netcdf/lib/libnetcdf.a" "$p/hdf5/lib/libhdf5_hl.a" "$p/hdf5/lib/libhdf5.a" -lz -lm
  done
  preserve netcdf "NetCDF-C 4.9.3 offline NetCDF4 integer data round-trip; matching HDF5 required"
}
xml() {
  fetch libxml2 GNOME/libxml2 d23960a130c5bb82779c9405fbbf85e65fb3c57c
  cat > "$W/xml.c" <<'EOF'
#include <libxml/parser.h>
#include <libxml/xpath.h>
#include <string.h>
int main(void){const char*s="<r><v>42</v></r>";xmlDocPtr d=xmlReadMemory(s,(int)strlen(s),0,0,XML_PARSE_NONET);if(!d)return 1;xmlXPathContextPtr c=xmlXPathNewContext(d);xmlXPathObjectPtr o=xmlXPathEvalExpression(BAD_CAST "number(/r/v)",c);int ok=o&&o->floatval==42;xmlXPathFreeObject(o);xmlXPathFreeContext(c);xmlFreeDoc(d);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    build libxml2 "$s" "$W/src/libxml2" -DLIBXML2_WITH_PYTHON=OFF -DLIBXML2_WITH_PROGRAMS=OFF -DLIBXML2_WITH_TESTS=OFF -DLIBXML2_WITH_MODULES=OFF -DLIBXML2_WITH_HTTP=OFF -DLIBXML2_WITH_ZLIB=OFF -DLIBXML2_WITH_LZMA=OFF -DLIBXML2_WITH_ICONV=ON
    p="$W/$s/libxml2"; check "$s" clang libxml2 "$W/xml.c" -I"$p/include/libxml2" "$p/lib/libxml2.a" -liconv -lm
  done
  preserve libxml2 "libxml2 2.14.6 XML and XPath; reconcile system libxml2 before app integration"
  fetch libxslt GNOME/libxslt 71be7a32637760d769b193d95e0c745ecb86b679
  cat > "$W/xslt.c" <<'EOF'
#include <libxml/parser.h>
#include <libxslt/xslt.h>
#include <libxslt/transform.h>
#include <string.h>
int main(void){const char*x="<r>42</r>",*s="<xsl:stylesheet version='1.0' xmlns:xsl='http://www.w3.org/1999/XSL/Transform'><xsl:template match='/'><out><xsl:value-of select='/r'/></out></xsl:template></xsl:stylesheet>";xmlDocPtr d=xmlReadMemory(x,(int)strlen(x),0,0,XML_PARSE_NONET);xsltStylesheetPtr st=xsltParseStylesheetDoc(xmlReadMemory(s,(int)strlen(s),0,0,XML_PARSE_NONET));if(!d||!st)return 1;xmlDocPtr o=xsltApplyStylesheet(st,d,0);if(!o)return 2;xmlChar*v=xmlNodeGetContent(xmlDocGetRootElement(o));int ok=v&&!xmlStrcmp(v,BAD_CAST "42");xmlFree(v);xmlFreeDoc(o);xsltFreeStylesheet(st);xmlFreeDoc(d);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    p="$W/$s"
    build libxslt "$s" "$W/src/libxslt" "-DCMAKE_PREFIX_PATH=$p/libxml2" -DLIBXSLT_WITH_PYTHON=OFF -DLIBXSLT_WITH_PROGRAMS=OFF -DLIBXSLT_WITH_TESTS=OFF -DLIBXSLT_WITH_CRYPTO=OFF -DLIBXSLT_WITH_MODULES=OFF
    check "$s" clang libxslt "$W/xslt.c" -I"$p/libxslt/include" -I"$p/libxml2/include/libxml2" "$p/libxslt/lib/libxslt.a" "$p/libxml2/lib/libxml2.a" -liconv -lm
  done
  preserve libxslt "libxslt 1.1.43 local stylesheet transformation; matching libxml2 required"
}
jpeg() {
  mkdir -p "$W/src/jpeg"
  curl -fL --retry 3 https://github.com/libjpeg-turbo/libjpeg-turbo/releases/download/3.1.1/libjpeg-turbo-3.1.1.tar.gz -o "$W/jpeg.tar.gz"
  printf '%s  %s\n' aadc97ea91f6ef078b0ae3a62bba69e008d9a7db19b34e4ac973b19b71b4217c "$W/jpeg.tar.gz" | shasum -a 256 -c -
  tar -xzf "$W/jpeg.tar.gz" --strip-components=1 -C "$W/src/jpeg"
  printf '%s\n' 'jpeg 3.1.1 SHA256 aadc97ea91f6ef078b0ae3a62bba69e008d9a7db19b34e4ac973b19b71b4217c' >> "$R/revisions.txt"
  cat > "$W/jpeg.c" <<'EOF'
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <jpeglib.h>
int main(void){struct jpeg_compress_struct c;struct jpeg_error_mgr e;unsigned char*data=0;unsigned long len=0;unsigned char pixel[3]={255,0,0};JSAMPROW row=pixel;c.err=jpeg_std_error(&e);jpeg_create_compress(&c);jpeg_mem_dest(&c,&data,&len);c.image_width=1;c.image_height=1;c.input_components=3;c.in_color_space=JCS_RGB;jpeg_set_defaults(&c);jpeg_start_compress(&c,TRUE);jpeg_write_scanlines(&c,&row,1);jpeg_finish_compress(&c);jpeg_destroy_compress(&c);int ok=len>4&&data[0]==0xff&&data[1]==0xd8;free(data);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    build jpeg "$s" "$W/src/jpeg" -DENABLE_SHARED=OFF -DENABLE_STATIC=ON -DWITH_SIMD=OFF -DWITH_TOOLS=OFF -DWITH_TESTS=OFF
    p="$W/$s/jpeg"; check "$s" clang jpeg "$W/jpeg.c" -I"$p/include" "$p/lib/libjpeg.a"
  done
  preserve jpeg "libjpeg-turbo 3.1.1 scalar JPEG encode fixture"
}
png() {
  fetch png pnggroup/libpng 2b978915d82377df13fcbb1fb56660195ded868a
  cat > "$W/png.c" <<'EOF'
#include <png.h>
#include <string.h>
int main(void){png_image im;memset(&im,0,sizeof(im));im.version=PNG_IMAGE_VERSION;im.width=1;im.height=1;im.format=PNG_FORMAT_RGB;unsigned char p[3]={7,8,9};if(!png_image_write_to_file(&im,"smoke.png",0,p,0,0))return 1;memset(&im,0,sizeof(im));im.version=PNG_IMAGE_VERSION;if(!png_image_begin_read_from_file(&im,"smoke.png"))return 2;im.format=PNG_FORMAT_RGB;unsigned char out[3]={0};int ok=png_image_finish_read(&im,0,out,0,0)&&!memcmp(p,out,3);png_image_free(&im);return !ok;}
EOF
  for s in host iphoneos iphonesimulator; do
    root="$(xcrun --sdk "$(sdk "$s")" --show-sdk-path)"
    build png "$s" "$W/src/png" -DPNG_SHARED=OFF -DPNG_STATIC=ON -DPNG_TESTS=OFF -DPNG_TOOLS=OFF "-DZLIB_LIBRARY=$root/usr/lib/libz.tbd" "-DZLIB_INCLUDE_DIR=$root/usr/include"
    p="$W/$s/png"; check "$s" clang png "$W/png.c" -I"$p/include" "$p/lib/libpng16.a" -lz -lm
  done
  preserve png "libpng 1.6.50 pixel round-trip; system zlib"
}
freetype() {
  fetch freetype freetype/freetype 42608f77f20749dd6ddc9e0536788eaad70ea4b5
  cat > "$W/ft.c" <<'EOF'
#include <ft2build.h>
#include FT_FREETYPE_H
int main(void){FT_Library l;if(FT_Init_FreeType(&l))return 1;FT_Int a,b,c;FT_Library_Version(l,&a,&b,&c);FT_Done_FreeType(l);return a!=2;}
EOF
  for s in host iphoneos iphonesimulator; do
    build freetype "$s" "$W/src/freetype" -DFT_DISABLE_ZLIB=ON -DFT_DISABLE_BZIP2=ON -DFT_DISABLE_PNG=ON -DFT_DISABLE_HARFBUZZ=ON -DFT_DISABLE_BROTLI=ON
    p="$W/$s/freetype"; check "$s" clang freetype "$W/ft.c" -I"$p/include/freetype2" "$p/lib/libfreetype.a" -lm
  done
  preserve freetype "FreeType 2.13.3 minimal initialization; glyph rendering test remains"
}
arrow() {
  fetch arrow apache/arrow 3ad0370a04ccdae638755b94c3c31c8760a11193
  # Xcode 26 libtool reports its version on stderr; verify the tool then
  # accept either output stream in Arrow's Apple-tool detector.
  xcrun --find libtool
  python3 - "$W/src/arrow/cpp/cmake_modules/BuildUtils.cmake" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); s=p.read_text()
old="OUTPUT_VARIABLE LIBTOOL_V_OUTPUT"
assert s.count(old)==1
s=s.replace(old,old+"\n                    ERROR_VARIABLE LIBTOOL_V_ERROR")
old='if(NOT "${LIBTOOL_V_OUTPUT}" MATCHES ".*cctools-([0-9.]+).*")'
assert s.count(old)==1
s=s.replace(old,'if(NOT "${LIBTOOL_V_OUTPUT} ${LIBTOOL_V_ERROR}" MATCHES ".*(cctools|Apple|LIBTOOL).*")')
p.write_text(s)
PY
  # Parquet uses Thrift's binary protocol locally, not its SSL transport.
  python3 - "$W/src/arrow/cpp/cmake_modules/ThirdpartyToolchain.cmake" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); s=p.read_text()
old='set(THRIFT_CMAKE_ARGS\n'
assert s.count(old)==1
p.write_text(s.replace(old,old+'      -DWITH_OPENSSL=OFF\n'))
PY
  cat > "$W/arrow.cc" <<'EOF'
#include <arrow/api.h>
#include <arrow/io/api.h>
#include <parquet/arrow/writer.h>
#include <parquet/arrow/reader.h>
int main(){arrow::Int64Builder b;if(!b.Append(42).ok())return 1;auto a=b.Finish();if(!a.ok())return 2;auto t=arrow::Table::Make(arrow::schema({arrow::field("v",arrow::int64())}),{*a});auto sink=arrow::io::FileOutputStream::Open("smoke.parquet");if(!sink.ok())return 3;auto props=parquet::WriterProperties::Builder().compression(parquet::Compression::UNCOMPRESSED)->build();if(!parquet::arrow::WriteTable(*t,arrow::default_memory_pool(),*sink,1,props).ok()||!(*sink)->Close().ok())return 4;auto in=arrow::io::ReadableFile::Open("smoke.parquet");if(!in.ok())return 5;std::unique_ptr<parquet::arrow::FileReader> r;if(!parquet::arrow::OpenFile(*in,arrow::default_memory_pool(),&r).ok())return 6;std::shared_ptr<arrow::Table>out;if(!r->ReadTable(&out).ok())return 7;return !t->Equals(*out);}
EOF
  for s in host iphoneos iphonesimulator; do
    build arrow "$s" "$W/src/arrow/cpp" -DARROW_BUILD_STATIC=ON -DARROW_BUILD_SHARED=OFF -DARROW_PARQUET=ON -DARROW_IPC=ON -DARROW_COMPUTE=OFF -DARROW_FILESYSTEM=ON -DARROW_DATASET=OFF -DARROW_BUILD_TESTS=OFF -DARROW_BUILD_UTILITIES=OFF -DARROW_BUILD_BENCHMARKS=OFF -DARROW_JEMALLOC=OFF -DARROW_MIMALLOC=OFF -DARROW_WITH_ZLIB=OFF -DARROW_WITH_ZSTD=OFF -DARROW_WITH_LZ4=OFF -DARROW_WITH_SNAPPY=OFF -DARROW_WITH_BROTLI=OFF -DARROW_WITH_BZ2=OFF -DARROW_DEPENDENCY_SOURCE=BUNDLED -DARROW_DEPENDENCY_USE_SHARED=OFF -DARROW_SIMD_LEVEL=NONE -DARROW_RUNTIME_SIMD_LEVEL=NONE -DARROW_WITH_BACKTRACE=OFF -DARROW_WITH_OPENSSL=OFF
    p="$W/$s/arrow"; libs=("$p/lib/libparquet.a" "$p/lib/libarrow.a")
    if [ -f "$p/lib/libarrow_bundled_dependencies.a" ]; then libs+=("$p/lib/libarrow_bundled_dependencies.a"); fi
    check "$s" clang++ arrow "$W/arrow.cc" -std=c++17 -I"$p/include" "${libs[@]}" -lm -framework CoreFoundation
  done
  preserve arrow "Apache Arrow 20.0.0 C++ / uncompressed Parquet round-trip, requires CoreFoundation on Apple targets; not PyArrow; bundled dependency audit required"
}
openblas_c() {
  fetch openblas OpenMathLib/OpenBLAS e0166008be8e466242aa76b2ff75ce3f0fbf574a
  cat > "$W/openblas.c" <<'EOF'
#include <math.h>
extern void dgesv_(int*,int*,double*,int*,int*,double*,int*,int*);
int main(void){int n=2,nrhs=1,lda=2,ldb=2,ipiv[2],info=-1;double a[]={3,1,1,2},b[]={9,8};dgesv_(&n,&nrhs,a,&lda,ipiv,b,&ldb,&info);return info||fabs(b[0]-2)>1e-10||fabs(b[1]-3)>1e-10;}
EOF
  for s in host iphoneos iphonesimulator; do
    build openblas "$s" "$W/src/openblas" -DTARGET=ARMV8 -DDYNAMIC_ARCH=OFF -DNOFORTRAN=ON -DC_LAPACK=ON -DBUILD_WITHOUT_LAPACK=OFF -DBUILD_WITHOUT_LAPACKE=OFF -DBUILD_STATIC_LIBS=ON -DBUILD_SHARED_LIBS=OFF -DUSE_THREAD=OFF -DUSE_OPENMP=OFF -DINTERFACE64=OFF -DBUILD_BENCHMARKS=OFF
    p="$W/$s/openblas"; test -f "$p/lib/libopenblas.a"
    check "$s" clang openblas "$W/openblas.c" "$p/lib/libopenblas.a" -lm
  done
  preserve openblas "OpenBLAS 0.3.34 LP64 C-translated LAPACK; dgesv solve verified on host and cross-linked; not a complete SciPy numerical validation"
}
arrow26() {
  fetch arrow26 apache/arrow 9e5d6978e9acf372cc989aaaf94e863fe8582c90
  # Patch only IDE source grouping after the pinned Boost archive is verified.
  python3 scripts/patch-arrow26-boost.py "$W/src/arrow26/cpp/cmake_modules/ThirdpartyToolchain.cmake" "$PWD/scripts/patch-boost-locale.cmake"
  python3 scripts/patch-arrow26-deployment.py "$W/src/arrow26/cpp/cmake_modules/ThirdpartyToolchain.cmake"
  cat > "$W/arrow26.cc" <<'EOF'
#include <arrow/api.h>
#include <arrow/io/api.h>
#include <arrow/compute/api.h>
#include <parquet/arrow/writer.h>
#include <parquet/arrow/reader.h>
int main(){arrow::Int64Builder b;if(!b.Append(42).ok())return 1;auto a=b.Finish();if(!a.ok())return 2;auto t=arrow::Table::Make(arrow::schema({arrow::field("v",arrow::int64())}),{*a});auto sink=arrow::io::FileOutputStream::Open("smoke.parquet");if(!sink.ok())return 3;auto props=parquet::WriterProperties::Builder().compression(parquet::Compression::UNCOMPRESSED)->build();if(!parquet::arrow::WriteTable(*t,arrow::default_memory_pool(),*sink,1,props).ok()||!(*sink)->Close().ok())return 4;auto in=arrow::io::ReadableFile::Open("smoke.parquet");if(!in.ok())return 5;auto r=parquet::arrow::OpenFile(*in,arrow::default_memory_pool());if(!r.ok())return 6;auto out=(*r)->ReadTable();return !out.ok()||!t->Equals(**out);}
EOF
  for s in host iphoneos iphonesimulator; do
    build arrow26 "$s" "$W/src/arrow26/cpp" -DARROW_BUILD_STATIC=ON -DARROW_BUILD_SHARED=OFF -DARROW_PARQUET=ON -DARROW_IPC=ON -DARROW_COMPUTE=ON -DARROW_ACERO=ON -DARROW_FILESYSTEM=ON -DARROW_DATASET=ON -DARROW_CSV=ON -DARROW_JSON=ON -DARROW_BUILD_TESTS=OFF -DARROW_BUILD_UTILITIES=OFF -DARROW_BUILD_BENCHMARKS=OFF -DARROW_JEMALLOC=OFF -DARROW_MIMALLOC=OFF -DARROW_WITH_ZLIB=ON -DARROW_WITH_ZSTD=ON -DARROW_WITH_LZ4=ON -DARROW_WITH_SNAPPY=ON -DARROW_WITH_BROTLI=OFF -DARROW_WITH_BZ2=OFF -DARROW_DEPENDENCY_SOURCE=BUNDLED -DARROW_DEPENDENCY_USE_SHARED=OFF -DARROW_SIMD_LEVEL=NONE -DARROW_RUNTIME_SIMD_LEVEL=NONE -DARROW_WITH_BACKTRACE=OFF -DARROW_WITH_OPENSSL=OFF -DARROW_S3=OFF -DARROW_FLIGHT=OFF -DARROW_GCS=OFF -DARROW_AZURE=OFF
    p="$W/$s/arrow26"
    if [ "$s" != host ]; then
      python3 scripts/verify-ios-static-archives.py "$p/lib" --sdk "$s" --report "$R/$s-arrow26-archive-audit.json"
    fi
    libs=("$p/lib/libparquet.a" "$p/lib/libarrow.a")
    if [ -f "$p/lib/libarrow_bundled_dependencies.a" ]; then libs+=("$p/lib/libarrow_bundled_dependencies.a"); fi
    check "$s" clang++ arrow26 "$W/arrow26.cc" -std=c++20 -I"$p/include" "${libs[@]}" -lm -lz -framework CoreFoundation
  done
  preserve arrow26 "Arrow C++ 26.0.1 with compute, dataset, IPC, Parquet, CSV, JSON and configured compression; basic uncompressed Parquet fixture only, no Python runtime validation"
}
case "$G" in
  geos) geometry;;
  proj) projection;;
  gdal) gdal;;
  hdf-netcdf) hdf;;
  xml) xml;;
  imaging) jpeg; png; freetype;;
  jpeg) jpeg;;
  png) png;;
  freetype) freetype;;
  arrow-parquet) arrow;;
  openblas-c) openblas_c;;
  arrow26) arrow26;;
  runtime-python) SCIENCE_RUNTIME_ONLY=duckdb python3 scripts/science-runtime-audit.py "$W" "$D" "$R";;
  *) exit 2;;
esac
