#include <stdint.h>
#include <float.h>
#include <math.h>
extern int format_real(double,int8_t *);
extern int parse_real(const int8_t *,double *);
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
extern int format_number(int,int8_t *);
extern int parse_number(const int8_t *,int *);
int main(void) {
 int8_t record[11];
 int test[]={0,-1,45,INT_MIN,INT_MAX};
 int got=0;
 for(int i=0;i<5;i++){
   char expected[12];
   assert(snprintf(expected,sizeof expected,"%11d",test[i])==11);
   assert(format_number(test[i],record)==0 && memcmp(record,expected,11)==0);
   assert(!parse_number(record,&got)&&got==test[i]);
 }
 const char fields[][12]={"    123ab45"," 2147483648","-2147483649","         42"};
 int codes[]={1001,1035,1035,0};
 for(int i=0;i<4;i++){
  int stat=parse_number((const int8_t *)fields[i],&got);
  printf("status=%d value=%d\n",stat,got);
  assert(stat==codes[i] && got==(i==3?42:INT_MAX));
 }
 double values[]={0.,-0.,4.25,-1.125,1./3.,DBL_MIN,DBL_TRUE_MIN,DBL_MAX};
 int8_t field[25],prior[25];
 double last=0.;
 FILE *records=fopen("native-real.bin","wb");
 assert(records);
 for(size_t i=0;i<sizeof values/sizeof *values;i++){
   assert(!format_real(values[i],field));
   assert(!parse_real(field,&last)&&!memcmp(&last,&values[i],sizeof last));
   assert(fwrite(field,1,25,records)==25);
 }
 assert(!fclose(records));
 memcpy(prior,field,25);
 assert(format_real(INFINITY,field)==-1&&!memcmp(prior,field,25));
 const char *bad[]={"abc","NaN","1.0E+999","1.25"};
 int statuses[]={1030,-1,1036,0};
 for(int i=0;i<4;i++){
   size_t n=strlen(bad[i]);
   memset(field,' ',25-n);
   memcpy(field+25-n,bad[i],n);
   assert(parse_real(field,&last)==statuses[i]&&last==(i==3?1.25:DBL_MAX));
 }
}
