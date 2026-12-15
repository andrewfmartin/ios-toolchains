#include <stdio.h>
#include <string.h>
#include "query.h"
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
    const char *tests[]={"SET threads=4", "SELECT 1; SELECT 2",
        "SELECT repeat('x',8192)", "SELECT 1", "SELECT * FROM range(5000)"};
    for(int i=0;i<5;i++) {
        bli_query job=BLI_QUERY_INIT;
        if (i==3) bli_interrupt(&job);
        out=tmpfile(); err=tmpfile();
        if (!out || !err) return 6;
        size_t limit=i==4?65536:32;
        rc=bli_query_into(&job,tests[i],out,err,5000,limit);
        if ((rc==0)!=(i==4) || ftell(out)>(long)limit) {
            fprintf(stderr,"bounded query %d failed rc=%d\n",i,rc);
            return 7;
        }
        if(i==4) {
            rewind(out); int lines=0,ch;
            while((ch=fgetc(out))!=EOF) lines+=ch=='\n';
            if(lines!=5001) return 8;
        }
        fclose(out); fclose(err);
        pthread_mutex_destroy(&job.lock);
    }
    puts("DuckDB adapter acceptance passed");return 0;
}
