/* Targeted in-memory SQL fixture. Not an installed terminal command.
 * Use a disposable sink. Engine memory_limit is not a hard process quota. */
#include "query.h"
#include <stdio.h>
#include <string.h>

// duckdb_static_extension.h at DuckDB v2.0.0 (d54cbbe3). The Apple
// SDK provides duckdb.h. DuckDB owns the descriptor layout and lifetime.
struct duckdb_extension_descriptor;
extern int32_t duckdb_extension_core_functions_describe(struct duckdb_extension_descriptor *);
extern int32_t duckdb_register_static_extension(int32_t (*)(struct duckdb_extension_descriptor *));

void bli_interrupt(bli_query *job) {
    pthread_mutex_lock(&job->lock);
    job->cancelled=1;
    if (job->live) duckdb_interrupt(job->live);
    pthread_mutex_unlock(&job->lock);
}

typedef struct { FILE *file; size_t left; } sink;
static int put(sink *out, unsigned char c) {
    if (!out->left || fputc(c,out->file)==EOF) return -1;
    --out->left;
    return 0;
}
static int field(sink *out, const char *s, size_t n) {
    if (!s || n>out->left || put(out,'"')) return -1;
    for (size_t i=0;i<n;i++) {
        if (!s[i] || (s[i]=='"' && put(out,'"')) || put(out,s[i])) return -1;
    }
    return put(out,'"');
}
static int cell(sink *out, duckdb_vector v, duckdb_type type, idx_t row) {
    uint64_t *valid=duckdb_vector_get_validity(v);
    if (valid && !duckdb_validity_row_is_valid(valid,row)) return 0;
    void *data=duckdb_vector_get_data(v);
    if (!data) return -1;
    if (type==DUCKDB_TYPE_VARCHAR) {
        duckdb_string_t *str=(duckdb_string_t *)data+row;
        return field(out,duckdb_string_t_data(str),duckdb_string_t_length(*str));
    }
    char text[32];
    long long number;
    switch(type) {
        case DUCKDB_TYPE_INTEGER: number=((int32_t *)data)[row]; break;
        case DUCKDB_TYPE_BIGINT: number=((int64_t *)data)[row]; break;
        default: return -1;
    }
    int n=snprintf(text,sizeof text,"%lld",number);
    return n<0 || (size_t)n>=sizeof text ? -1 : field(out,text,(size_t)n);
}
int bli_query_into(bli_query *job, const char *sql, FILE *out, FILE *err, idx_t max_rows, size_t bytes) {
    if (!job || !bytes || bytes>(64u<<20) || !sql || strlen(sql)>65536) return 2;
    sink target={out,bytes};
    duckdb_extracted_statements statements=NULL;
    duckdb_prepared_statement stmt=NULL;
    duckdb_data_chunk chunk=NULL;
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
        duckdb_set_config(cfg,"lock_configuration","true")!=DuckDBSuccess ||
        duckdb_set_config(cfg,"memory_limit","128MB")!=DuckDBSuccess) {
        fputs("DuckDB configuration rejected\n",err); goto done;
    }
    if (duckdb_open_ext(NULL,&db,cfg,&message)!=DuckDBSuccess) {
        fprintf(err,"DuckDB open: %s\n",message?message:"unknown error"); goto done;
    }
    if (duckdb_connect(db,&con)!=DuckDBSuccess) { fputs("DuckDB connect failed\n",err); goto done; }
    pthread_mutex_lock(&job->lock);
    job->live=con;
    int stopped=job->cancelled;
    pthread_mutex_unlock(&job->lock);
    if (stopped || duckdb_extract_statements(con,sql,&statements)!=1 ||
        duckdb_prepare_extracted_statement(con,statements,0,&stmt)!=DuckDBSuccess ||
        duckdb_prepared_statement_type(stmt)!=DUCKDB_STATEMENT_TYPE_SELECT) goto done;
    have_result=1;
    if (duckdb_execute_prepared_streaming(stmt,&result)!=DuckDBSuccess) goto done;
    idx_t cols=duckdb_column_count(&result);
    if (!cols || cols>1024) goto done;
    duckdb_type types[1024];
    for (idx_t c=0;c<cols;c++) {
        types[c]=duckdb_column_type(&result,c);
        if (types[c]!=DUCKDB_TYPE_VARCHAR && types[c]!=DUCKDB_TYPE_INTEGER &&
            types[c]!=DUCKDB_TYPE_BIGINT) goto done;
        const char *name=duckdb_column_name(&result,c);
        if (!name || (c && put(&target,',')) || field(&target,name,strlen(name))) goto done;
    }
    if (put(&target,'\n')) goto done;
    while ((chunk=duckdb_fetch_chunk(result))) {
        idx_t rows=duckdb_data_chunk_get_size(chunk);
        if (rows>max_rows) goto done;
        max_rows-=rows;
        for (idx_t r=0;r<rows;r++) {
            for (idx_t c=0;c<cols;c++)
                if ((c && put(&target,',')) ||
                    cell(&target,duckdb_data_chunk_get_vector(chunk,c),types[c],r)) goto done;
            if (put(&target,'\n')) goto done;
        }
        duckdb_destroy_data_chunk(&chunk);
    }
    if (!duckdb_result_error(&result) && !fflush(out)) rc=0;
done:
    pthread_mutex_lock(&job->lock);
    job->live=NULL;
    if (job->cancelled) rc=1;
    pthread_mutex_unlock(&job->lock);
    if(chunk)duckdb_destroy_data_chunk(&chunk);
    if(have_result)duckdb_destroy_result(&result);
    if(stmt)duckdb_destroy_prepare(&stmt);
    if(statements)duckdb_destroy_extracted(&statements);
    if(con)duckdb_disconnect(&con);
    if(db)duckdb_close(&db);
    if(cfg)duckdb_destroy_config(&cfg);
    if(message)duckdb_free(message);
    return rc;
}

int bli_duckdb_query(const char *sql, FILE *out, FILE *err, idx_t max_rows) {
    bli_query job=BLI_QUERY_INIT;
    int rc=bli_query_into(&job,sql,out,err,max_rows,1<<20);
    pthread_mutex_destroy(&job.lock);
    return rc;
}
