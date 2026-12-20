integer(4) function fold(a,n) bind(c)
 integer(4), intent(in) :: a(*)
 integer(4), value :: n
 integer :: i
 interface
  integer(4) function visit(i) bind(c)
   integer(4), value :: i
  end function
 end interface
 fold=0
 do i=1,n
  fold=fold+visit(popcnt(a(i)))
 end do
end function
complex(8) function rotate(z) bind(c)
 complex(8), value :: z
 rotate=cmplx(-aimag(z),real(z,8),kind=8)
end function
complex(8) function power(z, n) bind(c)
 complex(8), value :: z
 integer(4), value :: n
 power = z**n
end function
function word(i) bind(c)
 use, intrinsic :: iso_c_binding
 integer(c_size_t),value :: i
 integer(c_size_t) :: word
 word=i+c_sizeof(i)
end function
function section(invalid) bind(c) result(value)
 use, intrinsic :: iso_c_binding
 integer(c_int), value :: invalid
 integer(c_int) :: value
 integer(c_int) :: x(5) = [2, 3, 10, 20, 30]
 interface
  integer(c_int) function descend(x, invalid) bind(c)
   import :: c_int
   integer(c_int), intent(in) :: x(:)
   integer(c_int), value :: invalid
  end function
 end interface
 value = descend(x, invalid)
end function

function intrinsic_math(op,x) result(y) bind(c)
 use, intrinsic :: iso_c_binding
 integer(c_int), value :: op
 real(c_double), value :: x
 real(c_double) :: y
 select case(op)
 case(0)
  y = sin(x)
 case(1)
  y = cos(x)
 case(2)
  y = exp(x)
 case(3)
  y = log(x)
 case default
  y = sqrt(x)
 end select
end function
