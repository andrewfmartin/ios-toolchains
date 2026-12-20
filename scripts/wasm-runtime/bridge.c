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

extern double runtime_matrix(const CFI_cdesc_t *);
extern double reduce_matrix(const CFI_cdesc_t *);
int reduction(int invalid) {
 double x[12];
 for (int i=0; i<12; ++i) x[i] = i+1;
 CFI_CDESC_T(2) a = {0}, b = {0};
 CFI_cdesc_t *source = (CFI_cdesc_t *)&a, *view = (CFI_cdesc_t *)&b;
 CFI_index_t shape[] = {4,3}, lo[] = {3,0}, hi[] = {1,2}, step[] = {-2,2};
 if (invalid == 1) shape[1] = __PTRDIFF_MAX__ / 8;
 if (invalid == 2) shape[0] = -1;
 int status = CFI_establish(source, x, CFI_attribute_other, CFI_type_double, 0, 2, shape);
 if (status) return source->base_addr ? -1 : -status;
 if (invalid || source->elem_len != sizeof(double) || reduce_matrix(source) != 89 || runtime_matrix(source) != 89) return -2;
 if (CFI_establish(view, 0, CFI_attribute_pointer, CFI_type_double, 0, 2, 0)) return -3;
 if (CFI_section(view, source, lo, hi, step) || CFI_is_contiguous(view)) return -4;
 // First dimension runs backwards, second skips the middle column.
 // [4,2,12,10] -> 28 + 12 - 2
 if (runtime_matrix(view) != reduce_matrix(view)) return -5;
 return (int)reduce_matrix(view);
}

extern double masked_sum(const CFI_cdesc_t *, const CFI_cdesc_t *);
double masked(int mismatch) {
 double x[] = {1,2,3,4};
 _Bool keep[] = {1,0,0,1};
 CFI_CDESC_T(2) a = {0}, b = {0};
 CFI_cdesc_t *source = (CFI_cdesc_t *)&a, *mask = (CFI_cdesc_t *)&b;
 CFI_index_t shape[] = {2,2};
 if (CFI_establish(source, x, CFI_attribute_other, CFI_type_double, 0, 2, shape)) return -1;
 if (mismatch) shape[1] = 1;
 if (CFI_establish(mask, keep, CFI_attribute_other, CFI_type_Bool, 0, 2, shape)) return -2;
 return masked_sum(source, mask);
}

// Exercise both ownership attributes through the same CFI/Fortran boundary.
int owned(int mode) {
 CFI_CDESC_T(2) a = {0}, alias = {0};
 CFI_cdesc_t *owner = (CFI_cdesc_t *)&a;
 CFI_index_t lo[] = {-2,1}, hi[] = {-1,2};
 int attr = mode == 4 ? CFI_attribute_pointer : CFI_attribute_allocatable;
 if (CFI_establish(owner, 0, attr, CFI_type_double, 0, 2, 0)) return -1;
 if (mode == 1) hi[0] = __PTRDIFF_MAX__;
 if (mode == 2) hi[1] = __PTRDIFF_MAX__ / 8;
 if (mode == 3) hi[1] = 1 << 21;
 int status = CFI_allocate(owner, lo, hi, 0);
 if (status) return owner->base_addr ? -2 : -status;
 if (mode && mode != 4) return -3;
 if (!owner->base_addr || owner->dim[0].lower_bound != -2 || owner->dim[1].sm != 16 ||
     CFI_allocate(owner, lo, hi, 0) != CFI_ERROR_BASE_ADDR_NOT_NULL) return -4;
 double *values = owner->base_addr;
 for (int i=0; i<4; ++i) values[i] = i + 1;
 alias = a;
 if (CFI_deallocate((CFI_cdesc_t *)&alias) != CFI_INVALID_DESCRIPTOR) return -5;
 owner->dim[1].extent = __PTRDIFF_MAX__;
 if (CFI_deallocate(owner) != CFI_INVALID_DESCRIPTOR) return -6;
 owner->dim[1].extent = 2;
 double total = runtime_matrix(owner);
 if (CFI_deallocate(owner) || owner->base_addr ||
     CFI_deallocate(owner) != CFI_ERROR_BASE_ADDR_NULL) return -7;
 return (int)total;
}

extern void assign_section(const CFI_cdesc_t *, CFI_cdesc_t *);
int assignment(int invalid) {
 double x[] = {1,2,3,4}, y[] = {-1,-1,-1,-1,-1,-1};
 CFI_CDESC_T(1) a = {0}, b = {0};
 CFI_cdesc_t *src = (CFI_cdesc_t *)&a, *dst = (CFI_cdesc_t *)&b;
 CFI_index_t n = 4, m = invalid ? 2 : 3;
 if (CFI_establish(src, x, CFI_attribute_other, CFI_type_double, 0, 1, &n) ||
     CFI_establish(dst, y, CFI_attribute_other, CFI_type_double, 0, 1, &m)) return -1;
 dst->dim[0].sm *= 2;
 assign_section(src, dst);
 if (y[1]!=-1 || y[3]!=-1 || y[5]!=-1) return -2;
 return y[0]==3 && y[2]==2 && y[4]==1;
}

extern void multiply_matrix(const CFI_cdesc_t *,const CFI_cdesc_t *,CFI_cdesc_t *);
extern void _FortranAMatmulDirectReal8Real8(CFI_cdesc_t *, const CFI_cdesc_t *,
                                            const CFI_cdesc_t *, const char *, int);
int product(int invalid) {
 double a[] = {1,2,3,4,5,6}, b[] = {1,0,1,0,1,0}, c[4] = {0};
 CFI_CDESC_T(2) x = {0}, y = {0}, z = {0};
 CFI_cdesc_t *left=(CFI_cdesc_t *)&x, *right=(CFI_cdesc_t *)&y, *dst=(CFI_cdesc_t *)&z;
 CFI_index_t m[] = {2,3}, n[] = {(invalid & 1) ? 2 : 3,2}, out[] = {invalid == 4 ? 1 : 2,2};
 if (CFI_establish(left,a,CFI_attribute_other,CFI_type_double,0,2,m) ||
     CFI_establish(right,b,CFI_attribute_other,CFI_type_double,0,2,n) ||
     CFI_establish(dst,c,CFI_attribute_other,CFI_type_double,0,2,out)) return -1;
 if (invalid >= 2)
   _FortranAMatmulDirectReal8Real8(dst,left,right,"product",1);
 else
   multiply_matrix(left,right,dst);
 return c[0]==6 && c[1]==8 && c[2]==3 && c[3]==4;
}

extern double reduce_norm(const CFI_cdesc_t *);
// Exercise the nonallocating total NORM2 on a reversed section. The
// skipped elements are deliberately nonfinite. Refuse malformed sections
// before entering the unchecked Fortran intrinsic.
double section_norm(double scale, int invalid) {
 double x[] = {0, __builtin_nan(""), 3*scale, 4*scale, __builtin_nan(""), 0};
 CFI_CDESC_T(2) a = {0}, b = {0};
 CFI_cdesc_t *src = (CFI_cdesc_t *)&a, *view = (CFI_cdesc_t *)&b;
 CFI_index_t shape[] = {3,2}, lo[] = {2,1}, hi[] = {0,0}, step[] = {-2,-1};
 if (invalid) lo[0] = 3;
 if (CFI_establish(src, x, CFI_attribute_other, CFI_type_double, 0, 2, shape) ||
     CFI_establish(view, 0, CFI_attribute_pointer, CFI_type_double, 0, 2, 0) ||
     CFI_section(view, src, lo, hi, step)) return -1;
 if (invalid || CFI_is_contiguous(view)) return -2;
 return reduce_norm(view);
}

extern int copy_tile(const CFI_cdesc_t *, CFI_cdesc_t *);
int tile(int mismatch) {
 double x[] = {1,2,3,4,5,6}, y[] = {-1,-1,-1,-1};
 const double expected[] = {6,4,3,1};
 CFI_CDESC_T(2) a = {0}, b = {0}, c = {0};
 CFI_cdesc_t *src=(CFI_cdesc_t *)&a, *view=(CFI_cdesc_t *)&b, *dst=(CFI_cdesc_t *)&c;
 CFI_index_t shape[] = {3,2}, lo[] = {2,1}, hi[] = {0,0}, step[] = {-2,-1};
 CFI_index_t out[] = {2,mismatch ? 1 : 2};
 if (CFI_establish(src,x,CFI_attribute_other,CFI_type_double,0,2,shape) ||
     CFI_establish(view,0,CFI_attribute_pointer,CFI_type_double,0,2,0) ||
     CFI_section(view,src,lo,hi,step) || CFI_is_contiguous(view) ||
     CFI_establish(dst,y,CFI_attribute_other,CFI_type_double,0,2,out)) return -2;
 int result = copy_tile(view,dst);
 for (int i=0;i<6;i++) if (x[i]!=i+1) return -3;
 for (int i=0;i<4;i++) if (y[i]!=(mismatch ? -1 : expected[i])) return -4;
 return result;
}
