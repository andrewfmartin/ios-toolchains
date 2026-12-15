#import <Foundation/Foundation.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>
#include <poll.h>
extern int node_ios_main(int,char **);
extern int ios_system(const char *);
extern void ios_switchSession(const void *);
extern void ios_setContext(const void *);
extern void ios_setStreams(FILE *,FILE *,FILE *);
extern int ios_kill(void);
extern void initializeEnvironment(void);

int probe_node(int argc, char **argv) { return node_ios_main(argc,argv); }
static char session[]="probe";
static char concurrent[]="peer";
static int ready[2];
// ios_system initializes thread streams only when null. Set both layers
// explicitly so a reused caller thread never points to a closed FILE.
extern __thread FILE *thread_stdin, *thread_stdout, *thread_stderr;
static void bind_streams(FILE *in, FILE *out) {
    ios_setStreams(in,out,stderr);
    thread_stdin=in;
    thread_stdout=out;
    thread_stderr=stderr;
}
static int test(const char *cmd,int expected,const char *text) {
    FILE *in=fopen("/dev/null","r"), *out=tmpfile();
    if (!in || !out) return 1;
    bind_streams(in,out);
    int status=ios_system(cmd);
    fflush(out);
    rewind(out);
    char data[256]={0};
    fread(data,1,sizeof(data)-1,out);
    fprintf(stderr,"status=%d expected=%d output=[%s]\n",status,expected,data);
    bind_streams(stdin,stdout);
    fclose(in);
    fclose(out);
    return status!=expected || strcmp(text,data);
}
static void *peer(void *unused) {
    @autoreleasepool {
        ios_switchSession(concurrent);
        ios_setContext(concurrent);
        int rc=test("node -e 'process.env.PROBE_ID=\"peer\";setTimeout(()=>console.log(process.env.PROBE_ID),100)'",0,"peer\n");
        return (void *)(intptr_t)rc;
    }
}
static void *interrupt(void *unused) {
    @autoreleasepool {
        // Wait for actual output. Cold simulator startup under contention
        // can outlast the former ten second polling budget.
        struct pollfd fd = {ready[0], POLLIN, 0};
        char buffer[6];
        size_t used = 0;
        while (used < sizeof(buffer) && poll(&fd,1,60000)>0) {
            ssize_t n = read(ready[0],buffer+used,sizeof(buffer)-used);
            if (n<=0) break;
            used += n;
        }
        if (used==6 && !memcmp(buffer,"READY\n",6)) {
            ios_switchSession(session);
            ios_setContext(session);
            fprintf(stderr,"streamed READY before completion, interrupting\n");
            fprintf(stderr,"ios_kill result=%d\n",ios_kill());
            return NULL;
        }
        fprintf(stderr,"readiness failure bytes=%zu\n",used);
        return (void *)1;
    }
}
int main(void) {
    @autoreleasepool {
        initializeEnvironment();
        ios_switchSession(session);
        ios_setContext(session);
        if(test("node --version",0,"v26.12.1\n")) return 2;
        if(test("node -e 'console.log(process.release.name,process.version);setTimeout(()=>console.log(42),10)'",0,"node v26.12.1\n42\n")) return 3;
        pthread_t other;
        if(pthread_create(&other,NULL,peer,NULL)) return 4;
        int rc=test("node -e 'process.env.PROBE_ID=\"main\";setTimeout(()=>console.log(process.env.PROBE_ID),100)'",0,"main\n");
        void *result;
        pthread_join(other,&result);
        if(rc || result) return 5;
        if (pipe(ready)) return 6;
        FILE *output=fdopen(ready[1],"w");
        FILE *in=fopen("/dev/null","r");
        if(!output || !in) return 6;
        bind_streams(in,output);
        if(pthread_create(&other,NULL,interrupt,NULL)) return 7;
        rc=ios_system("node -e 'console.log(\"READY\");setTimeout(()=>console.log(\"late\"),12000)'");
        pthread_join(other,&result);
        fprintf(stderr,"interrupted rc=%d\n",rc);
        bind_streams(stdin,stdout);
        fclose(output);
        close(ready[0]);
        fclose(in);
        if(rc!=130 || result) return 8;
        return test("node -e 'console.log(6*7)'",0,"42\n");
    }
}
