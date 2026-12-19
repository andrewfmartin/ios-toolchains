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
