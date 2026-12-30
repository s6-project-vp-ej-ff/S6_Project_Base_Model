import secrets

PRIME = 65537 #chosing a small prime for now, later we can use PRIME = (2^512)-1


def eval_polynomial(coeffs, x, prime = PRIME):

    #finding f(x) = coeffs[0] + coeffs[1]*x + coeffs[2]*x^2 + ... (mod prime)

    res = 0
    for power, coeff in enumerate(coeffs):
        term = (coeff * pow(x, power, prime)) % prime
        res = (res + term) % prime
    return res


def split_secret(secret_int, k, n, prime = PRIME):

    # inp: n,k and the fn gives n shares, such that with k of n shares we can reconstruct the original secret
    # f(x) = secret + a1*x + a2*x^2 + ... + a{k-1}*x^{k-1}
    # Degree is k - 1, so any k points needed to get poly

    coeffs = [secret_int] + [secrets.randbelow(prime) for _ in range(k - 1)]

    shares = []
    for x in range(1, n + 1):
        y = eval_polynomial(coeffs, x, prime)
        shares.append((x, y))
    return shares


def reconstruct_secret(shares, prime = PRIME):

    # reconstructing secret from Lagrange interpolation (mostly AI generated part)

    if not shares:
        return prime+1
    xs = [x for x,y in shares]
    if len(set(xs)) != len(xs):
        return prime+1

    secret = 0
    for i, (xi, yi) in enumerate(shares):
        num = 1
        den = 1
        for j, (xj, yj) in enumerate(shares):
            if i == j:
                continue
            num = (num * (-xj)) % prime
            den = (den * (xi - xj)) % prime
        lagrange_coeff = (num * pow(den, -1, prime)) % prime
        secret = (secret + yi * lagrange_coeff) % prime

    return secret


if __name__ == "__main__":
    # testing
    k=3
    n=5
    original_secret = 12345
    print(f"Original secret: {original_secret}")

    shares = split_secret(original_secret, k, n)
    print(f"\nGenerated {n} shares (threshold k={k}):")
    for x,y in shares:
        print(f"  Share {x}: (x={x}, y={y})")

    # example of success k=3
    subset_3 = [shares[0], shares[2], shares[4]]
    recovered_3 = reconstruct_secret(subset_3)
    print(f"\nReconstructed with 3 shares matches? {recovered_3 == original_secret}")

    # example of failure k-1=2
    subset_2 = [shares[0], shares[1]]
    recovered_2 = reconstruct_secret(subset_2)
    print(f"Reconstructed with 2 shares matches? {recovered_2 == original_secret}")
