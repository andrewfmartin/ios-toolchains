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
