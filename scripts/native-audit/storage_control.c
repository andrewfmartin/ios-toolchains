// Standalone interoperability control. All consumers take the same lease.
#include <hdf5.h>
#include <netcdf.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#define REQUIRE(ok) do { if (!(ok)) { fprintf(stderr, "failed line %d: %s\n", __LINE__, #ok); abort(); } } while (0)
#define NC(call) do { int rc = (call); if (rc != NC_NOERR) { fprintf(stderr, "%s\n", nc_strerror(rc)); abort(); } } while (0)

static pthread_mutex_t storage = PTHREAD_MUTEX_INITIALIZER;

static void roundtrip(unsigned index) {
    char path[64];
    snprintf(path, sizeof(path), "roundtrip-%u.nc", index);
    int file, dim, var, input[256], output[256];
    for (int i=0; i<256; ++i) input[i] = (int)index*1000 + i;
    NC(nc_create(path, NC_NETCDF4 | NC_NOCLOBBER, &file));
    NC(nc_def_dim(file, "x", 256, &dim));
    NC(nc_def_var(file, "values", NC_INT, 1, &dim, &var));
    NC(nc_def_var_deflate(file, var, 0, 1, 4));
    NC(nc_enddef(file));
    NC(nc_put_var_int(file, var, input));
    NC(nc_close(file));

    hid_t h = H5Fopen(path, H5F_ACC_RDONLY, H5P_DEFAULT);
    REQUIRE(h >= 0);
    hid_t d = H5Dopen2(h, "/values", H5P_DEFAULT);
    REQUIRE(d >= 0);
    hid_t properties = H5Dget_create_plist(d);
    REQUIRE(properties >= 0);
    size_t size = 1;
    unsigned level = 0, flags = 0;
    REQUIRE(H5Pget_filter_by_id2(properties, H5Z_FILTER_DEFLATE, &flags, &size,
                                &level, 0, NULL, NULL) >= 0 && size == 1 && level == 4);
    hid_t space = H5Dget_space(d);
    REQUIRE(space >= 0 && H5Sget_simple_extent_npoints(space) == 256);
    REQUIRE(H5Dread(d, H5T_NATIVE_INT, H5S_ALL, H5S_ALL, H5P_DEFAULT, output) >= 0);
    for (int i=0; i<256; ++i) REQUIRE(output[i] == input[i]);
    REQUIRE(H5Sclose(space) >= 0 && H5Pclose(properties) >= 0 && H5Dclose(d) >= 0);
    REQUIRE(H5Fget_obj_count(h, H5F_OBJ_ALL) == 1 && H5Fclose(h) >= 0);
    NC(nc_open(path, NC_NOWRITE, &file));
    REQUIRE(nc_inq_varid(file, "absent", &var) == NC_ENOTVAR);
    NC(nc_inq_varid(file, "values", &var));
    NC(nc_get_var_int(file, var, output));
    NC(nc_close(file));
    for (int i=0; i<256; ++i) REQUIRE(output[i] == input[i]);
    REQUIRE(H5Fget_obj_count(H5F_OBJ_ALL, H5F_OBJ_ALL) == 0);
    REQUIRE(unlink(path) == 0);
}

static void *caller(void *p) {
    unsigned base = *(unsigned *)p;
    for (unsigned i=0; i<16; ++i) {
        REQUIRE(pthread_mutex_lock(&storage) == 0);
        roundtrip(base+i);
        REQUIRE(pthread_mutex_unlock(&storage) == 0);
    }
    return NULL;
}

int main(void) {
    unsigned major, minor, patch;
    hbool_t threadsafe = 0;
    REQUIRE(H5get_libversion(&major, &minor, &patch) >= 0);
    REQUIRE(H5is_library_threadsafe(&threadsafe) >= 0);
    REQUIRE(H5PLset_loading_state(0) >= 0);
    printf("HDF5 %u.%u.%u threadsafe=%d NetCDF %s\n", major, minor, patch, (int)threadsafe, nc_inq_libvers());
    pthread_t threads[4];
    unsigned bases[] = {0,16,32,48};
    for (int i=0; i<4; ++i) REQUIRE(!pthread_create(&threads[i], NULL, caller, bases+i));
    for (int i=0; i<4; ++i) REQUIRE(!pthread_join(threads[i], NULL));
    NC(nc_finalize());
    REQUIRE(H5close() >= 0);
    puts("64 serialized compressed readbacks, missing variable recovery and object cleanup passed");
}
