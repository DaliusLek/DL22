import numpy as np
from index_processing import calculate_index, NODATA

TOLERANCE = 0.000001


def print_results(nir, red, expected, result):
    print(f"{'NIR':>8} {'RED':>8} {'Tikimasi':>16} {'Gauta':>16}")

    for n, r, e, a in zip(nir, red, expected, result):
        print(f"{n:8.2f} {r:8.2f} {e:16.8f} {a:16.8f}")


def test_ndvi_normal():
    nir = np.array([0.6, 0.2, 0.4], dtype=np.float32)
    red = np.array([0.2, 0.6, 0.4], dtype=np.float32) # pirmo bandymo duomenys

    expected = np.array([0.5, -0.5, 0.0]) # tikimasi gauti rezultata toki

    # NDVi skaiciavimo funkcijos iskvietimas
    result, valid = calculate_index("NDVI", {
        "B08_10m": nir,
        "B04_10m": red
    })
    # paklaidos skaiciavimas
    error = np.max(np.abs(result - expected))

    print("\nBANDYMAS 1 - Iprastos reiksmes\n")
    print_results(nir, red, expected, result)

    print(f"\nDidziausia paklaida: {error:.12f}")
    print(f"Leistina paklaida:   {TOLERANCE:.12f}")

    assert valid.all()
    assert error <= TOLERANCE # paklaidos tikrinimas


def test_ndvi_boundary():
    nir = np.array([0.5, 0.0, 0.0], dtype=np.float32)
    red = np.array([0.0, 0.5, 0.0], dtype=np.float32) # cia antro bandymo duomenys nir ir red

    expected = np.array([1.0, -1.0, NODATA]) # cia kas tikimasi gauti skaiciavime naudojant virsuj esancius duomenis


    # ndvi skaiciavimo funkc iskvietimas 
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
    assert error <= TOLERANCE # paklaidos tikrinimas 
    assert result[2] == NODATA # dalybos is nulio rezultato tikrinimas
    assert not valid[2] 