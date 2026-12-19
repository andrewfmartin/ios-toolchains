function masked_sum(a, mask) bind(c) result(s)
 use, intrinsic :: iso_c_binding
 real(c_double), intent(in) :: a(:,:)
 logical(c_bool), intent(in) :: mask(:,:)
 real(c_double) :: s
 s = sum(a, mask=mask)
end function
