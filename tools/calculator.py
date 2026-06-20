import math
import operator
from typing import Union, Literal
from langchain_core.tools import tool

@tool
def calculator(
    operation: Literal["add", "subtract", "multiply", "divide", "power"], 
    a: float, 
    b: float
) -> Union[float, str]:
    """
    A mathematical calculator tool for adding, subtracting, multiplying, dividing, or powering two numbers.
    
    Args:
        operation (str): The mathematical operation to perform.
        a (float): The first number (or base).
        b (float): The second number (or exponent).
        
    Returns:
        float | str: The result of the calculation, or an error message if invalid.
    """
    try:
        if operation == "add":
            return float(operator.add(a, b))
        elif operation == "subtract":
            return float(operator.sub(a, b))
        elif operation == "multiply":
            return float(operator.mul(a, b))
        elif operation == "divide":
            if b == 0:
                return "Error: Cannot divide by zero. Please provide a non-zero denominator."
            return float(operator.truediv(a, b))
        elif operation == "power":
            # Safety guards to prevent CPU exhaustion or overflow
            if abs(b) > 1000:
                return "Error: Exponent is too large. Exponent must be between -1000 and 1000 to prevent CPU exhaustion."
            if abs(a) > 1e10 and b > 10:
                return "Error: Base is too large for the requested exponent, leading to overflow."
            return float(math.pow(a, b))
        else:
            return f"Error: Unknown operation '{operation}'"
    except OverflowError:
        return "Error: Calculation resulted in an overflow (number too large)."
    except ZeroDivisionError:
        return "Error: Division by zero."
    except Exception as e:
        return f"Error evaluating: {str(e)}"