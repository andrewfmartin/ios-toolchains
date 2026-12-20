#include <cmath>
extern "C" double cpp_math(int op, double x) {
  switch (op) {
  case 0: return std::sin(x);
  case 1: return std::cos(x);
  case 2: return std::exp(x);
  case 3: return std::log(x);
  default: return std::sqrt(x);
  }
}
