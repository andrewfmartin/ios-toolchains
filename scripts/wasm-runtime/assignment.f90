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
