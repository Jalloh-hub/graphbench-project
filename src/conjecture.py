from dataclasses import dataclass
from typing import List


@dataclass
class Conjecture:
    conjecture_id: int
    graph_classes: list

    x_invariant: str
    y_invariant: str

    sign: str  # '<=' or '>='

    coefficients: List[float]  # [c1, c2, ...] for c1*x + c2*x^2 + ...
    intercept: float
    degree: int

    raw_expression: str

    def polynomial(self, x: float) -> float:
        """Evaluate intercept + sum(coef[i] * x^(i+1))."""
        result = self.intercept
        for i, c in enumerate(self.coefficients):
            result += c * (x ** (i + 1))
        return result

    def violation(self, x: float, y: float) -> float:
        """
        Conjecture: y <sign> poly(x).
        Violation > 0 means counter-example.
        """
        poly = self.polynomial(x)
        if self.sign == "<=":
            # Conjecture: y <= poly. Violation: y - poly.
            return y - poly
        else:
            # Conjecture: y >= poly. Violation: poly - y.
            return poly - y
