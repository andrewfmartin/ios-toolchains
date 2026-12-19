function reduce_matrix(a) bind(c) result(s)
 use, intrinsic :: iso_c_binding
 real(c_double), intent(in) :: a(:,:)
 real(c_double) :: s
 s = sum(a) + maxval(a) - minval(a)
end function
