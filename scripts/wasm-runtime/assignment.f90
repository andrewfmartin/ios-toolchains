subroutine assign_section(source, destination) bind(c)
  use, intrinsic :: iso_c_binding
  real(c_double), intent(in) :: source(:)
  real(c_double), intent(out) :: destination(:)
  real(c_double), allocatable :: work(:)
  work = source
  work = work(size(work):1:-1)
  work = work(2:)
  destination = work
  deallocate(work)
end subroutine
integer function reserve_matrix(n) bind(c)
  use, intrinsic :: iso_c_binding
  integer(c_int64_t), value :: n
  integer(c_int) :: status
  real(c_double), allocatable :: work(:,:)
  reserve_matrix = -103
  if (n < 0) return
  allocate(work(-2:n-3,2:3),stat=status)
  if (status /= 0) then
    reserve_matrix = -status
    if (allocated(work)) reserve_matrix = -100
    return
  end if
  reserve_matrix = -101
  if (size(work,kind=c_int64_t) /= n*2) return
  if (n > 1024) return
  work(:,:) = 3.0_c_double
  reserve_matrix = int(sum(work))
  deallocate(work,stat=status)
  if (status /= 0 .or. allocated(work)) reserve_matrix = -102
end function

subroutine multiply_matrix(a,b,c) bind(c)
  use, intrinsic :: iso_c_binding
  real(c_double), intent(in) :: a(:,:), b(:,:)
  real(c_double), intent(out) :: c(:,:)
  c(:,:) = matmul(a,b)
end subroutine
integer function copy_tile(source,dest) bind(c)
  use iso_c_binding
  real(c_double),intent(in):: source(:,:)
  real(c_double),intent(inout):: dest(:,:)
  type tile
    real(c_double),allocatable :: data(:,:)
  end type
  type(tile) :: original,copy
  integer :: stat
  copy_tile=-1
  if (any(shape(source)/=shape(dest))) return
  allocate(original%data(size(source,1),size(source,2)),stat=stat)
  if (stat/=0) return
  original%data(:,:)=source(:,:)
  copy=original
  original%data(:,:)=0
  dest(:,:)=copy%data(:,:)
  copy_tile=0
end function
