integer(c_int) function format_number(n, record) bind(C)
  use iso_c_binding
  integer(c_int), value :: n
  integer(c_int8_t), intent(out) :: record(11)
  character(11) :: line
  integer :: stat, i
  write(line,'(i11)',iostat=stat) n
  if (stat == 0) then
    do i=1,11
      record(i) = iachar(line(i:i))
    end do
  end if
  format_number = stat
end function
integer(c_int) function parse_number(record, n) bind(C)
  use iso_c_binding
  integer(c_int8_t), intent(in) :: record(11)
  integer(c_int), intent(inout) :: n
  character(11) :: line
  integer :: stat, i, x
  do i=1,11
    line(i:i) = achar(iand(int(record(i)),255))
  end do
  read(line,'(i11)',iostat=stat) x
  if (stat == 0) n = x
  parse_number = stat
end function

! 17 significant digits suffice to exchange finite IEEE binary64 values.
! Keep application refusal (-1) distinct from Flang IOSTAT.
integer(c_int) function format_real(x, record) bind(C)
  use iso_c_binding
  real(c_double), value :: x
  integer(c_int8_t), intent(inout) :: record(25)
  character(25) :: line
  integer :: stat, i
  format_real = -1
  if (ibits(transfer(x,0_c_int64_t),52,11) == 2047) return
  write(line,'(es25.16e3)',iostat=stat) x
  if (stat == 0) then
    do i=1,25
      record(i) = iachar(line(i:i))
    end do
  end if
  format_real = stat
end function

integer(c_int) function parse_real(record, value) bind(C)
  use iso_c_binding
  integer(c_int8_t), intent(in) :: record(25)
  real(c_double), intent(inout) :: value
  real(c_double) :: x
  character(25) :: line
  integer :: stat, i
  do i=1,25
    line(i:i) = achar(iand(int(record(i)),255))
  end do
  read(line,'(es25.16e3)',iostat=stat) x
  parse_real = stat
  if (stat /= 0) return
  parse_real = -1
  if (ibits(transfer(x,0_c_int64_t),52,11) == 2047) return
  value = x
  parse_real = 0
end function
