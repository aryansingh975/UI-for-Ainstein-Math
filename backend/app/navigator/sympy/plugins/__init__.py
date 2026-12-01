"""Chapter-specific SymPy verification plugins inside `navigator/`.

Each plugin validates step geometry/algebra for structured NCERT problem schemas:
- `polynomials.py`: Class 10 Ch. 2 (`zeroes_of`, `value_of`, `relation_of`, `quadratic_with`, etc.)
- `linear_pair.py`: Class 10 Ch. 3 (`pair_form`, `pair_solve`, `pair_verify`, variable relabeling)
"""

from . import polynomials, linear_pair

__all__ = ["polynomials", "linear_pair"]
