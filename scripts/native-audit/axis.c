#include "proj_shared.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    for (int n=0; n<4; n++) {
        PJ_CONTEXT *ctx=proj_context_create();
        if (!ctx || proj_context_set_enable_network(ctx,0) ||
            !proj_context_set_database_path(ctx,argv[1],NULL,NULL)) return 3;
        const char *ver=proj_context_get_database_metadata(ctx,"PROJ.VERSION");
        if (!ver || strcmp(ver,"9.6.2")) return 4;
        PJ *raw=proj_create_crs_to_crs(ctx,"EPSG:4326","EPSG:3857",NULL);
        PJ *p=raw ? proj_normalize_for_visualization(ctx,raw) : NULL;
        if (!p) return 5;
        PJ_COORD xy=proj_trans(p,PJ_FWD,proj_coord(10,20,0,0));
        PJ_COORD ll=proj_trans(p,PJ_INV,xy);
        if (!(fabs(xy.xy.x-1113194.90793)<0.01 && fabs(xy.xy.y-2273030.92699)<0.01 &&
              fabs(ll.xy.x-10)<1e-8 && fabs(ll.xy.y-20)<1e-8)) return 6;
        printf("offline axis %d %.7f %.7f\n",n,xy.xy.x,xy.xy.y);
        proj_destroy(p); proj_destroy(raw); proj_context_destroy(ctx);
    }
    return 0;
}
