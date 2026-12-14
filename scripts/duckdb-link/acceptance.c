#include <stdio.h>
#include <string.h>
#include "duckdb.h"
extern int bli_duckdb_query(const char *,FILE *,FILE *,idx_t);
int main(void) {
    FILE *out=tmpfile(), *err=tmpfile();
    if (!out || !err) return 2;
    int rc=bli_duckdb_query("SELECT sum(i)::BIGINT AS total FROM range(1,101) t(i)",out,err,10);
    char data[256]={0}; rewind(out);
    size_t n=fread(data,1,sizeof(data)-1,out);
    int ok=rc==0 && n==strlen("\"total\"\n\"5050\"\n") && !strcmp(data,"\"total\"\n\"5050\"\n");
    fclose(out); fclose(err);
    if (!ok) return 3;
    for (int i=0;i<4;i++) {
        out=tmpfile();err=tmpfile(); if (!out||!err) return 4;
        const char *sql=i==1?"SELECT missing_column":i==2?"SELECT * FROM range(11)":"SELECT 42 AS answer";
        rc=bli_duckdb_query(sql,out,err,10);
        fclose(out); fclose(err);
        if ((i==0||i==3)?rc!=0:rc==0) return 5;
    }
    puts("DuckDB adapter acceptance passed");return 0;
}
