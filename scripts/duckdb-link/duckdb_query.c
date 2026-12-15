/* Targeted in-memory SQL fixture. Not an installed terminal command.
 * Materialized result and DuckDB memory_limit are not hard process quotas. */
#include "duckdb.h"
#include <stdio.h>
#include <string.h>

// duckdb_static_extension.h at DuckDB v2.0.0 (d54cbbe3). The Apple
// SDK provides duckdb.h. DuckDB owns the descriptor layout and lifetime.
struct duckdb_extension_descriptor;
extern int32_t duckdb_extension_core_functions_describe(struct duckdb_extension_descriptor *);
extern int32_t duckdb_register_static_extension(int32_t (*)(struct duckdb_extension_descriptor *));

static int field(FILE *out, const char *s) {
    if (!s || fputc('"',out)==EOF) return -1;
    for (;*s;s++) {
        if (*s=='"' && fputc('"',out)==EOF) return -1;
        if (fputc(*s,out)==EOF) return -1;
    }
    return fputc('"',out)==EOF?-1:0;
}
int bli_duckdb_query(const char *sql, FILE *out, FILE *err, idx_t max_rows) {
    if (!sql || !out || !err || !max_rows || max_rows>100000) return 2;
    duckdb_config cfg=NULL; duckdb_database db=NULL; duckdb_connection con=NULL;
    duckdb_result result={0}; int have_result=0; char *message=NULL; int rc=1;
    // Registration is idempotent for the same descriptor, before each open.
    if (strcmp(duckdb_library_version(),"v2.0.0") ||
        duckdb_register_static_extension(duckdb_extension_core_functions_describe)) {
        fputs("DuckDB version or static core_functions registration failed\n",err);
        return 1;
    }
    if (duckdb_create_config(&cfg)!=DuckDBSuccess ||
        duckdb_set_config(cfg,"enable_external_access","false")!=DuckDBSuccess ||
        duckdb_set_config(cfg,"autoinstall_known_extensions","false")!=DuckDBSuccess ||
        duckdb_set_config(cfg,"autoload_known_extensions","false")!=DuckDBSuccess ||
        duckdb_set_config(cfg,"threads","1")!=DuckDBSuccess ||
        duckdb_set_config(cfg,"memory_limit","128MB")!=DuckDBSuccess) {
        fputs("DuckDB configuration rejected\n",err); goto done;
    }
    if (duckdb_open_ext(NULL,&db,cfg,&message)!=DuckDBSuccess) {
        fprintf(err,"DuckDB open: %s\n",message?message:"unknown error"); goto done;
    }
    if (duckdb_connect(db,&con)!=DuckDBSuccess) { fputs("DuckDB connect failed\n",err); goto done; }
    have_result=1;
    if (duckdb_query(con,sql,&result)!=DuckDBSuccess) {
        const char *e=duckdb_result_error(&result);fprintf(err,"DuckDB query: %s\n",e?e:"unknown error");goto done;
    }
    idx_t rows=duckdb_row_count(&result),cols=duckdb_column_count(&result);
    if (rows>max_rows || cols>1024) { fputs("DuckDB result exceeds output limit\n",err);goto done; }
    for (idx_t c=0;c<cols;c++) {
        if ((c && fputc(',',out)==EOF)||field(out,duckdb_column_name(&result,c))<0) goto done;
    }
    if (cols && fputc('\n',out)==EOF) goto done;
    for (idx_t r=0;r<rows;r++) {
        for (idx_t c=0;c<cols;c++) {
            if (c && fputc(',',out)==EOF) goto done;
            if (!duckdb_value_is_null(&result,c,r)) {
                char *v=duckdb_value_varchar(&result,c,r);
                if (!v) goto done;
                int f=field(out,v);duckdb_free(v);if(f<0)goto done;
            }
        }
        if (fputc('\n',out)==EOF) goto done;
    }
    rc=fflush(out)==0?0:1;
done:
    if(have_result)duckdb_destroy_result(&result);
    if(con)duckdb_disconnect(&con);
    if(db)duckdb_close(&db);
    if(cfg)duckdb_destroy_config(&cfg);
    if(message)duckdb_free(message);
    return rc;
}
