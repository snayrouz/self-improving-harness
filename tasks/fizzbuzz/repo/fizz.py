def fizzbuzz(n):
    """Return 'Fizz', 'Buzz', 'FizzBuzz' or str(n)."""
    if n % 3 == 0:
        return "Fizz"
    if n % 5 == 0:
        return "Buzz"
    if n % 15 == 0:
        return "FizzBuzz"
    return str(n)
