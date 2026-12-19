typedef _Complex double pair;
extern pair rotate(pair);
extern int fold(const int*, int);
int visit(int x) { return x+1; }
int check(int count) {
 if(count<0 || count>3) return -1;
 int x[]={-1,0,127};
 pair z=rotate(3.0+4.0i);
 if(__real__ z!=-4 || __imag__ z!=3) return -1;
 return fold(x,count);
}
extern pair power(pair z, int n);
extern __SIZE_TYPE__ word(__SIZE_TYPE__);
__SIZE_TYPE__ pass(__SIZE_TYPE__ n){return word(n);}
int powcheck(int n) {
 pair z = power(1+1.0i,n);
 if(n==3) return __real__ z==-2 && __imag__ z==2;
 if(n==-1) return __real__ z==0.5 && __imag__ z==-0.5;
 return __real__ z==1 && __imag__ z==0;
}

#include <ISO_Fortran_binding.h>
int descend(const CFI_cdesc_t *src, int invalid) {
 if (src->version != CFI_VERSION || src->rank != 1 ||
     src->elem_len != sizeof(int) || src->dim[0].extent != 5 ||
     !CFI_is_contiguous(src)) return -1;
 CFI_CDESC_T(1) storage = {0};
 CFI_cdesc_t *view = (CFI_cdesc_t *)&storage;
 view->version = src->version;
 view->attribute = CFI_attribute_other;
 view->rank = 1;
 view->type = src->type;
 view->elem_len = src->elem_len;
 CFI_index_t end = src->dim[0].lower_bound, begin = end + (invalid ? 5 : 4), stride = -2;
 int rc = CFI_section(view, src, &begin, &end, &stride);
 if (rc) return -rc;
 if (invalid || view->dim[0].extent != 3 || CFI_is_contiguous(view)) return -2;
 int value = 0;
 for (int i=0; i<3; ++i) {
   CFI_index_t index = view->dim[0].lower_bound + i;
   const int *element = CFI_address(view, &index);
   if (element != (const int *)src->base_addr + (4-2*i)) return -3;
   value += *element;
 }
 return value;
}
