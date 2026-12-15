#include <stdio.h>
#include <string.h>
#include "duckdb.h"
extern int bli_duckdb_query(const char *,FILE *,FILE *,idx_t);
int main(void) {
    FILE *out=tmpfile(), *err=tmpfile();
    if (!out || !err) return 2;
    int rc=bli_duckdb_query("SELECT sum(abs(-i))::BIGINT AS total FROM range(1,101) t(i)",out,err,10);
    char data[256]={0}; rewind(out);
    size_t n=fread(data,1,sizeof(data)-1,out);
    int ok=rc==0 && n==strlen("\"total\"\n\"5050\"\n") && !strcmp(data,"\"total\"\n\"5050\"\n");
    if (!ok) {
        fprintf(stderr,"adapter rc=%d bytes=%zu output=[%s]\n",rc,n,data);
        rewind(err); int ch; while((ch=fgetc(err))!=EOF) fputc(ch,stderr);
    }
    fclose(out); fclose(err);
    if (!ok) return 3;
    for (int i=0;i<5;i++) {
        out=tmpfile();err=tmpfile(); if (!out||!err) return 4;
        const char *sql=i==4?"SELECT * FROM read_csv('/unavailable/offline.csv')":i==1?"SELECT missing_column":i==2?"SELECT * FROM range(11)":"SELECT abs(-42) AS answer";
        rc=bli_duckdb_query(sql,out,err,10);
        int bad=(i==0||i==3)?rc!=0:rc==0;
        if(bad){fprintf(stderr,"fixture %d rc=%d\n",i,rc);rewind(err);int ch;while((ch=fgetc(err))!=EOF)fputc(ch,stderr);}
        fclose(out); fclose(err);
        if(bad) return 5;
    }
    puts("DuckDB adapter acceptance passed");return 0;
}
