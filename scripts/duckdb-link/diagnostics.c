#include "duckdb.h"
#include <stdio.h>
#include <string.h>
static const char *keys[]={"enable_external_access","autoinstall_known_extensions","autoload_known_extensions","threads","memory_limit"};
static const char *vals[]={"false","false","false","1","128MB"};
static int query(duckdb_connection con,const char *sql,int64_t expected,idx_t rows) {
    duckdb_result res={0};
    fprintf(stderr,"QUERY %s\n",sql);
    int rc=duckdb_query(con,sql,&res)!=DuckDBSuccess;
    if(rc) fprintf(stderr,"SQL error: %s\n",duckdb_result_error(&res));
    else {
        idx_t n=duckdb_row_count(&res);
        int64_t v=n?duckdb_value_int64(&res,0,0):0;
        fprintf(stderr,"rows=%llu first=%lld\n",(unsigned long long)n,(long long)v);
        rc=n!=rows || !n || duckdb_value_is_null(&res,0,0) || v!=expected;
    }
    duckdb_destroy_result(&res);return rc;
}
int main(int argc,char **argv) {
    setvbuf(stderr,NULL,_IONBF,0);
    if(argc!=2) return 2;
    fprintf(stderr,"DuckDB %s mode=%s\n",duckdb_library_version(),argv[1]);
    duckdb_config cfg=NULL;duckdb_database db=NULL;duckdb_connection con=NULL,other=NULL;
    char *error=NULL;int rc=1;
    if(!strcmp(argv[1],"config")) {
        int failed=0;
        for(int i=0;i<5;i++){
            if(duckdb_create_config(&cfg)!=DuckDBSuccess) return 1;
            int bad=duckdb_set_config(cfg,keys[i],vals[i])!=DuckDBSuccess;
            fprintf(stderr,"config %s=%s: %s\n",keys[i],vals[i],bad?"REJECTED":"OK");
            failed|=bad;duckdb_destroy_config(&cfg);
        }
        return failed;
    }
    if(!strcmp(argv[1],"secure")){
        if(duckdb_create_config(&cfg)!=DuckDBSuccess) goto done;
        for(int i=0;i<5;i++) if(duckdb_set_config(cfg,keys[i],vals[i])!=DuckDBSuccess){
            fprintf(stderr,"secure config rejected: %s\n",keys[i]);goto done;
        }
        if(duckdb_open_ext(NULL,&db,cfg,&error)!=DuckDBSuccess){
            fprintf(stderr,"open_ext: %s\n",error?error:"unknown");goto done;
        }
    } else if(!strcmp(argv[1],"raw")){
        if(duckdb_open(NULL,&db)!=DuckDBSuccess){fprintf(stderr,"raw open failed\n");goto done;}
    } else goto done;
    fprintf(stderr,"open OK\n");
    if(duckdb_connect(db,&con)!=DuckDBSuccess){fprintf(stderr,"connect failed\n");goto done;}
    fprintf(stderr,"connect OK\n");
    int failed=0;
    failed|=query(con,"SELECT 1",1,1);
    failed|=query(con,"SELECT 1+1",2,1);
    failed|=query(con,"SELECT * FROM range(10)",0,10);
    failed|=query(con,"SELECT sum(i)::BIGINT FROM range(1,101) t(i)",5050,1);
    failed|=query(con,"SELECT count(*) FROM range(10)",10,1);
    failed|=query(con,"SELECT abs(-42)",42,1);
    failed|=query(con,"SELECT max(i) FROM range(10) t(i)",9,1);
    failed|=query(con,"SELECT count(*) FROM duckdb_extensions() WHERE extension_name='core_functions' AND loaded",1,1);
    if(failed) goto done;
    for(int i=0;i<10;i++) if(query(con,"SELECT 42",42,1)) goto done;
    if(duckdb_connect(db,&other)!=DuckDBSuccess) goto done;
    if(query(other,"SELECT 7",7,1)||query(con,"SELECT 8",8,1)) goto done;
    rc=0;
done:
    if(other)duckdb_disconnect(&other);
    if(con)duckdb_disconnect(&con);
    if(db)duckdb_close(&db);
    if(cfg)duckdb_destroy_config(&cfg);
    if(error)duckdb_free(error);
    fprintf(stderr,"mode %s exit=%d\n",argv[1],rc);return rc;
}
