import numpy as np
from index_processing import calculate_index, NODATA

TOLERANCE = 0.000001


def print_results(nir, red, expected, result):
    print(f"{'NIR':>8} {'RED':>8} {'Tikimasi':>16} {'Gauta':>16}")

    for n, r, e, a in zip(nir, red, expected, result):
        print(f"{n:8.2f} {r:8.2f} {e:16.8f} {a:16.8f}")


def test_ndvi_normal():
    nir = np.array([0.6, 0.2, 0.4], dtype=np.float32)
    red = np.array([0.2, 0.6, 0.4], dtype=np.float32)

    expected = np.array([0.5, -0.5, 0.0])

    result, valid = calculate_index("NDVI", {
        "B08_10m": nir,
        "B04_10m": red
    })

    error = np.max(np.abs(result - expected))

    print("\nBANDYMAS 1 - Iprastos reiksmes\n")
    print_results(nir, red, expected, result)

    print(f"\nDidziausia paklaida: {error:.12f}")
    print(f"Leistina paklaida:   {TOLERANCE:.12f}")

    assert valid.all()
    assert error <= TOLERANCE


def test_ndvi_boundary():
    nir = np.array([0.5, 0.0, 0.0], dtype=np.float32)
    red = np.array([0.0, 0.5, 0.0], dtype=np.float32)

    expected = np.array([1.0, -1.0, NODATA])

    result, valid = calculate_index("NDVI", {
        "B08_10m": nir,
        "B04_10m": red
    })

    error = np.max(np.abs(result[:2] - expected[:2]))

    print("\nBANDYMAS 2 - Ribines reiksmes\n")
    print_results(nir, red, expected, result)

    print(f"\nDidziausia paklaida: {error:.12f}")
    print(f"Leistina paklaida:   {TOLERANCE:.12f}")
    print(f"Dalybos is nulio rezultatas: {result[2]:.0f}")
    print(f"Tikimasi NoData: {NODATA:.0f}")

    assert valid[:2].all()
    assert error <= TOLERANCE
    assert result[2] == NODATA
    assert not valid[2]