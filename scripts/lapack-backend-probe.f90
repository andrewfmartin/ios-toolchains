! Common LP64 numerical and preliminary timing fixture for every backend.
program lapack_probe
  use, intrinsic :: iso_c_binding
  use, intrinsic :: ieee_arithmetic
  implicit none
  integer, parameter :: n=8, m=256
  integer :: i,j,k,info,ipiv(n),ticks0,ticks1,rate
  real(c_double) :: a(2,2), b(2), w(2), work(256), u(2,2), vt(2,2), sigma(2)
  real(c_double) :: h(n,n), h0(n,n), rhs(n), rhs0(n), residual
  complex(c_double_complex) :: z(2,2), zb(2), expected(2), z0(2,2)
  real(c_double), allocatable :: x(:,:),y(:,:),c(:,:)
  a=reshape([3d0,1d0,1d0,2d0],[2,2]); b=[9d0,8d0]
  call dgesv(2,1,a,2,ipiv,b,2,info)
  if(info/=0 .or. any(.not.ieee_is_finite(b)) .or. maxval(abs(b-[2d0,3d0]))>1d-12) stop 1
  a=reshape([1d0,2d0,2d0,4d0],[2,2]); b=[3d0,6d0]
  call dgesv(2,1,a,2,ipiv,b,2,info)
  if(info<=0) stop 2
  print *, 'DGESV singular INFO=',info
  do j=1,n
    do i=1,n
      h(i,j)=1d0/(i+j-1)
    end do
  end do
  h0=h; rhs=matmul(h,spread(1d0,1,n)); rhs0=rhs
  call dgesv(n,1,h,n,ipiv,rhs,n,info)
  residual=maxval(abs(matmul(h0,rhs)-rhs0))
  if(info/=0 .or. any(.not.ieee_is_finite(rhs)) .or. .not.ieee_is_finite(residual) .or. residual>1d-12) stop 3
  print *, 'Hilbert residual=',residual,' solution error=',maxval(abs(rhs-1d0))
  a=reshape([2d0,1d0,1d0,2d0],[2,2])
  call dsyev('V','U',2,a,2,w,work,256,info)
  if(info/=0 .or. any(.not.ieee_is_finite(w)) .or. maxval(abs(w-[1d0,3d0]))>1d-12) stop 4
  a=reshape([3d0,0d0,0d0,2d0],[2,2])
  call dgesvd('A','A',2,2,a,2,sigma,u,2,vt,2,work,256,info)
  if(info/=0 .or. any(.not.ieee_is_finite(sigma)) .or. maxval(abs(sigma-[3d0,2d0]))>1d-12) stop 5
  z=reshape([cmplx(2d0,1d0,kind=c_double),cmplx(1d0,-1d0,kind=c_double), &
             cmplx(0d0,1d0,kind=c_double),cmplx(3d0,0d0,kind=c_double)],[2,2])
  z0=z; expected=[cmplx(1d0,2d0,kind=c_double),cmplx(-2d0,1d0,kind=c_double)]
  zb=matmul(z0,expected)
  call zgesv(2,1,z,2,ipiv,zb,2,info)
  if(info/=0 .or. any(.not.ieee_is_finite(abs(zb))) .or. maxval(abs(zb-expected))>1d-12) stop 6
  allocate(x(m,m),y(m,m),c(m,m))
  x=1d0; y=1d0; c=0d0
  call dgemm('N','N',m,m,m,1d0,x,m,y,m,0d0,c,m)
  if(any(.not.ieee_is_finite(c)) .or. maxval(abs(c-real(m,c_double)))>1d-10) stop 7
  call system_clock(ticks0,rate)
  do k=1,10
    call dgemm('N','N',m,m,m,1d0,x,m,y,m,0d0,c,m)
  end do
  call system_clock(ticks1)
  print *, 'DGEMM elapsed seconds=',real(ticks1-ticks0,c_double)/rate
  print *, 'DGESV DSYEV DGESVD ZGESV DGEMM numerical fixtures passed'
end program
