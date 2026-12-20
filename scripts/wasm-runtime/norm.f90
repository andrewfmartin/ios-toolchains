function reduce_norm(a) bind(c) result(s)
 use, intrinsic :: iso_c_binding
 real(c_double), intent(in) :: a(:,:)
 real(c_double) :: s
 s = norm2(a)
end function
